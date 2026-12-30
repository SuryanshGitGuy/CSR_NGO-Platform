from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ConfidenceLevel,
    Document,
    DocumentReviewStatus,
    DocumentType,
    Engagement,
    EngagementStatus,
    Evidence,
    EvidenceVerificationStatus,
    MetricSet,
    Milestone,
    NGOProfile,
    Organization,
    Review,
    ReviewState,
    ScoreSnapshot,
    SectorType,
    VerificationStatus,
)

REQUIRED_NGO_DOC_TYPES = frozenset(
    {DocumentType.CSR_1, DocumentType.REG_12A, DocumentType.REG_80G}
)

PRIOR_PERFORMANCE = 70.0
SHRINKAGE_K = 2.0


def compute_review_score(
    core_scores: dict[str, float | int],
    sector_scores: dict[str, float | int],
    sector: SectorType,
    metric_set: MetricSet,
) -> float:
    """Compute raw 0-100 score R = ((WeightedAvg - 1) / 4) * 100 from MetricSet weights."""
    core_def: dict[str, Any] = metric_set.core_metrics
    sector_def: dict[str, Any] = metric_set.sector_modules.get(sector.value, {})

    missing_core = [k for k in core_def if k not in core_scores]
    if missing_core:
        raise ValueError(f"Missing core metric scores: {missing_core}")
    missing_sector = [k for k in sector_def if k not in sector_scores]
    if missing_sector:
        raise ValueError(f"Missing {sector.value} sector metric scores: {missing_sector}")

    weighted_avg = 0.0
    for key, cfg in core_def.items():
        val = float(core_scores[key])
        if not 1.0 <= val <= 5.0:
            raise ValueError(f"Score for '{key}' must be between 1 and 5")
        weighted_avg += val * float(cfg["weight"])

    for key, cfg in sector_def.items():
        val = float(sector_scores[key])
        if not 1.0 <= val <= 5.0:
            raise ValueError(f"Score for '{key}' must be between 1 and 5")
        weighted_avg += val * float(cfg["weight"])

    return round(((weighted_avg - 1.0) / 4.0) * 100.0, 2)


def compute_bayesian_performance(
    raw_scores: list[float],
    *,
    p_prior: float = PRIOR_PERFORMANCE,
    k: float = SHRINKAGE_K,
) -> tuple[float, ConfidenceLevel]:
    """Bayesian-smoothed Performance Score (0-100) and Confidence Badge."""
    n = len(raw_scores)
    if n == 0:
        perf = p_prior
    else:
        avg_r = sum(raw_scores) / n
        perf = (n * avg_r + k * p_prior) / (n + k)

    if n < 2:
        conf = ConfidenceLevel.LOW
    elif n <= 4:
        conf = ConfidenceLevel.MEDIUM
    else:
        conf = ConfidenceLevel.HIGH
    return round(perf, 2), conf


def recompute_ngo_score_snapshot(
    db: Session,
    ngo_org_id: UUID,
    *,
    metric_version: str = "1.0.0",
) -> ScoreSnapshot:
    """Recompute deterministic Trust Score & Bayesian Performance Score and append ScoreSnapshot."""
    org = db.get(Organization, ngo_org_id)
    today = date.today()

    docs = db.execute(
        select(Document).where(Document.organization_id == ngo_org_id)
    ).scalars().all()

    approved_required_docs = [
        d
        for d in docs
        if d.doc_type in REQUIRED_NGO_DOC_TYPES
        and d.review_status == DocumentReviewStatus.APPROVED
    ]
    approved_types = {d.doc_type for d in approved_required_docs}
    docs_verified_pts = round(40.0 * len(approved_types) / len(REQUIRED_NGO_DOC_TYPES), 2)

    all_required_approved = len(approved_types) == len(REQUIRED_NGO_DOC_TYPES)
    all_required_valid = all_required_approved and all(
        (d.valid_until is None or d.valid_until >= today)
        for d in approved_required_docs
    )
    active_validity_pts = 20.0 if all_required_valid else 0.0

    completed_engagements = db.execute(
        select(Engagement).where(
            Engagement.ngo_org_id == ngo_org_id,
            Engagement.status.in_(
                [EngagementStatus.COMPLETED, EngagementStatus.FINAL_REVIEW]
            ),
        )
    ).scalars().all()
    verified_engagements_pts = min(25.0, len(completed_engagements) * 5.0)

    rejected_or_expired_docs = sum(
        1
        for d in docs
        if d.review_status
        in (DocumentReviewStatus.REJECTED, DocumentReviewStatus.EXPIRED)
    )
    flagged_evidence_count = len(
        db.execute(
            select(Evidence)
            .join(Milestone, Evidence.milestone_id == Milestone.id)
            .join(Engagement, Milestone.engagement_id == Engagement.id)
            .where(
                Engagement.ngo_org_id == ngo_org_id,
                Evidence.verification_status == EvidenceVerificationStatus.FLAGGED,
            )
        )
        .scalars()
        .all()
    )
    suspended_penalty = (
        15.0 if org and org.verification_status == VerificationStatus.SUSPENDED else 0.0
    )
    clean_moderation_pts = max(
        0.0,
        15.0
        - (rejected_or_expired_docs * 5.0)
        - (flagged_evidence_count * 5.0)
        - suspended_penalty,
    )

    trust_score = round(
        docs_verified_pts
        + active_validity_pts
        + verified_engagements_pts
        + clean_moderation_pts,
        2,
    )

    published_reviews = db.execute(
        select(Review)
        .join(Engagement, Review.engagement_id == Engagement.id)
        .where(
            Engagement.ngo_org_id == ngo_org_id,
            Review.state != ReviewState.SUPERSEDED,
        )
        .order_by(Review.created_at.asc())
    ).scalars().all()

    raw_scores = [float(r.computed_score) for r in published_reviews]
    perf_score, confidence = compute_bayesian_performance(raw_scores)

    snapshot = ScoreSnapshot(
        ngo_org_id=ngo_org_id,
        trust_score=trust_score,
        performance_score=perf_score,
        confidence_level=confidence,
        review_count=len(raw_scores),
        components={
            "trust": {
                "docs_verified": docs_verified_pts,
                "active_validity": active_validity_pts,
                "verified_engagements": verified_engagements_pts,
                "clean_moderation_record": clean_moderation_pts,
            },
            "performance": {
                "raw_review_scores": raw_scores,
                "sector_prior": PRIOR_PERFORMANCE,
                "smoothing_k": SHRINKAGE_K,
            },
        },
        metric_version=metric_version,
        computed_at=datetime.now(timezone.utc),
    )
    db.add(snapshot)
    db.flush()
    return snapshot


def compute_fit_score(
    profile: NGOProfile | None,
    *,
    sector: SectorType | None = None,
    state: str | None = None,
    district: str | None = None,
    min_budget: int | None = None,
    max_budget: int | None = None,
) -> tuple[float, dict[str, float]]:
    """Compute Fit Score (0-100): SectorMatch (40%) + StateDistrictMatch (35%) + BudgetBandMatch (25%)."""
    if profile is None:
        return 0.0, {"sector_match": 0.0, "geography_match": 0.0, "budget_match": 0.0}

    # 1. Sector Match (40%)
    if sector is None:
        sector_pts = 40.0
    elif sector.value in profile.sectors:
        sector_pts = 40.0
    else:
        sector_pts = 0.0

    # 2. State / District Match (35%)
    locs = profile.states_districts or []
    if state is None and district is None:
        geo_pts = 35.0
    elif state is not None and district is not None:
        exact = any(
            loc.get("state", "").strip().lower() == state.strip().lower()
            and loc.get("district", "").strip().lower() == district.strip().lower()
            for loc in locs
        )
        state_only = any(
            loc.get("state", "").strip().lower() == state.strip().lower()
            for loc in locs
        )
        geo_pts = 35.0 if exact else (20.0 if state_only else 0.0)
    elif state is not None:
        state_only = any(
            loc.get("state", "").strip().lower() == state.strip().lower()
            for loc in locs
        )
        geo_pts = 35.0 if state_only else 0.0
    else:
        assert district is not None
        district_only = any(
            loc.get("district", "").strip().lower() == district.strip().lower()
            for loc in locs
        )
        geo_pts = 35.0 if district_only else 0.0

    # 3. Budget Band Match (25%)
    if min_budget is None and max_budget is None:
        budget_pts = 25.0
    else:
        q_min = min_budget if min_budget is not None else 0
        q_max = max_budget if max_budget is not None else 10**15
        p_min = int(profile.min_budget_inr)
        p_max = int(profile.max_budget_inr)
        overlap_low = max(q_min, p_min)
        overlap_high = min(q_max, p_max)
        if overlap_low > overlap_high:
            budget_pts = 0.0
        elif min_budget is None or max_budget is None or q_min == q_max:
            budget_pts = 25.0
        else:
            ratio = (overlap_high - overlap_low) / float(q_max - q_min)
            budget_pts = round(min(25.0, 25.0 * ratio), 2)

    total = round(sector_pts + geo_pts + budget_pts, 2)
    return total, {
        "sector_match": sector_pts,
        "geography_match": geo_pts,
        "budget_match": budget_pts,
    }
