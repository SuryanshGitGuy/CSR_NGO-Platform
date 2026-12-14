from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import PLATFORM_ADMIN_ROLES, get_optional_current_user
from app.db.session import get_db
from app.models import (
    ConfidenceLevel,
    Document,
    DocumentReviewStatus,
    Engagement,
    EngagementStatus,
    NGOProfile,
    Organization,
    OrgType,
    Review,
    ReviewState,
    ScoreSnapshot,
    SectorType,
    User,
    VerificationStatus,
    VisibilityLevel,
)
from app.schemas.common import (
    DocumentSummaryOut,
    NGODetailOut,
    NGOListItemOut,
    NGOProfileOut,
    NGOSearchItemOut,
    OrganizationOut,
    ReviewOut,
    ScoreSnapshotOut,
)
from app.services.scoring import compute_fit_score

router = APIRouter(prefix="/ngos", tags=["NGOs"])


def _can_view_active_engagements(
    db: Session,
    *,
    ngo_org_id: UUID,
    visibility: VisibilityLevel,
    viewer: User | None,
) -> bool:
    if visibility == VisibilityLevel.PUBLIC:
        return True
    if viewer is None:
        return False
    if viewer.role in PLATFORM_ADMIN_ROLES or viewer.organization_id == ngo_org_id:
        return True
    if visibility == VisibilityLevel.VERIFIED_COMPANIES:
        viewer_org = db.get(Organization, viewer.organization_id)
        return (
            viewer_org is not None
            and viewer_org.org_type == OrgType.COMPANY
            and viewer_org.verification_status == VerificationStatus.VERIFIED
        )
    return False


@router.get("/search", response_model=list[NGOSearchItemOut])
def search_ngos(
    sector: SectorType | None = Query(default=None),
    state: str | None = Query(default=None),
    district: str | None = Query(default=None),
    min_budget: int | None = Query(default=None, ge=0),
    max_budget: int | None = Query(default=None, ge=0),
    verified_only: bool = Query(default=False),
    current_user: User | None = Depends(get_optional_current_user),
    db: Session = Depends(get_db),
) -> list[NGOSearchItemOut]:
    stmt = select(Organization).where(Organization.org_type == OrgType.NGO)
    if verified_only:
        stmt = stmt.where(Organization.verification_status == VerificationStatus.VERIFIED)

    orgs = db.execute(stmt.order_by(Organization.created_at.asc())).scalars().all()
    results: list[NGOSearchItemOut] = []

    for org in orgs:
        profile = db.execute(
            select(NGOProfile).where(NGOProfile.organization_id == org.id)
        ).scalar_one_or_none()

        if sector is not None:
            if profile is None or sector.value not in profile.sectors:
                continue

        if state is not None:
            if profile is None or not any(
                loc.get("state", "").strip().lower() == state.strip().lower()
                for loc in profile.states_districts
            ):
                continue

        if district is not None:
            if profile is None or not any(
                loc.get("district", "").strip().lower() == district.strip().lower()
                for loc in profile.states_districts
            ):
                continue

        if min_budget is not None or max_budget is not None:
            if profile is None:
                continue
            q_min = min_budget if min_budget is not None else 0
            q_max = max_budget if max_budget is not None else 10**15
            if max(q_min, profile.min_budget_inr) > min(q_max, profile.max_budget_inr):
                continue

        fit_score, fit_breakdown = compute_fit_score(
            profile,
            sector=sector,
            state=state,
            district=district,
            min_budget=min_budget,
            max_budget=max_budget,
        )

        latest_score = db.execute(
            select(ScoreSnapshot)
            .where(ScoreSnapshot.ngo_org_id == org.id)
            .order_by(ScoreSnapshot.computed_at.desc())
            .limit(1)
        ).scalar_one_or_none()

        approved_docs = db.execute(
            select(Document).where(
                Document.organization_id == org.id,
                Document.review_status == DocumentReviewStatus.APPROVED,
            )
        ).scalars().all()

        visibility = (
            profile.active_engagement_visibility
            if profile is not None
            else VisibilityLevel.VERIFIED_COMPANIES
        )
        active_count: int | None = None
        if _can_view_active_engagements(
            db, ngo_org_id=org.id, visibility=visibility, viewer=current_user
        ):
            active_rows = db.execute(
                select(Engagement).where(
                    Engagement.ngo_org_id == org.id,
                    Engagement.status == EngagementStatus.ACTIVE,
                )
            ).scalars().all()
            active_count = len(active_rows)

        results.append(
            NGOSearchItemOut(
                organization=OrganizationOut.model_validate(org),
                profile=NGOProfileOut.model_validate(profile) if profile else None,
                fit_score=fit_score,
                fit_breakdown=fit_breakdown,
                trust_score=latest_score.trust_score if latest_score else 0.0,
                performance_score=(
                    latest_score.performance_score if latest_score else 70.0
                ),
                confidence_level=(
                    latest_score.confidence_level
                    if latest_score
                    else ConfidenceLevel.LOW
                ),
                review_count=latest_score.review_count if latest_score else 0,
                active_engagement_count=active_count,
                active_engagement_visibility=visibility,
                approved_document_count=len(approved_docs),
            )
        )

    results.sort(
        key=lambda item: (item.fit_score, item.trust_score, item.performance_score),
        reverse=True,
    )
    return results


@router.get("", response_model=list[NGOListItemOut])
def list_ngos(
    sector: str | None = Query(default=None),
    state: str | None = Query(default=None),
    verification_status: VerificationStatus | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[NGOListItemOut]:
    stmt = select(Organization).where(Organization.org_type == OrgType.NGO)
    if verification_status is not None:
        stmt = stmt.where(Organization.verification_status == verification_status)
    stmt = stmt.order_by(Organization.created_at.asc())
    orgs = db.execute(stmt).scalars().all()

    results: list[NGOListItemOut] = []
    for org in orgs:
        profile = db.execute(
            select(NGOProfile).where(NGOProfile.organization_id == org.id)
        ).scalar_one_or_none()

        if sector and (profile is None or sector.upper() not in profile.sectors):
            continue
        if state:
            if profile is None or not any(
                loc.get("state", "").lower() == state.lower()
                for loc in profile.states_districts
            ):
                continue

        latest_score = db.execute(
            select(ScoreSnapshot)
            .where(ScoreSnapshot.ngo_org_id == org.id)
            .order_by(ScoreSnapshot.computed_at.desc())
            .limit(1)
        ).scalar_one_or_none()

        approved_docs = db.execute(
            select(Document).where(
                Document.organization_id == org.id,
                Document.review_status == DocumentReviewStatus.APPROVED,
            )
        ).scalars().all()

        results.append(
            NGOListItemOut(
                organization=OrganizationOut.model_validate(org),
                profile=NGOProfileOut.model_validate(profile) if profile else None,
                latest_score=(
                    ScoreSnapshotOut.model_validate(latest_score)
                    if latest_score
                    else None
                ),
                approved_document_count=len(approved_docs),
            )
        )

    return results


@router.get("/{org_id}", response_model=NGODetailOut)
def get_ngo_detail(org_id: UUID, db: Session = Depends(get_db)) -> NGODetailOut:
    org = db.get(Organization, org_id)
    if org is None or org.org_type != OrgType.NGO:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="NGO organization not found",
        )

    profile = db.execute(
        select(NGOProfile).where(NGOProfile.organization_id == org.id)
    ).scalar_one_or_none()

    latest_score = db.execute(
        select(ScoreSnapshot)
        .where(ScoreSnapshot.ngo_org_id == org.id)
        .order_by(ScoreSnapshot.computed_at.desc())
        .limit(1)
    ).scalar_one_or_none()

    docs = db.execute(
        select(Document)
        .where(Document.organization_id == org.id)
        .order_by(Document.created_at.desc())
    ).scalars().all()

    reviews = db.execute(
        select(Review)
        .join(Engagement, Review.engagement_id == Engagement.id)
        .where(
            Engagement.ngo_org_id == org.id,
            Review.state != ReviewState.SUPERSEDED,
        )
        .order_by(Review.created_at.desc())
    ).scalars().all()

    return NGODetailOut(
        organization=OrganizationOut.model_validate(org),
        profile=NGOProfileOut.model_validate(profile) if profile else None,
        latest_score=(
            ScoreSnapshotOut.model_validate(latest_score) if latest_score else None
        ),
        documents=[DocumentSummaryOut.model_validate(d) for d in docs],
        reviews=[ReviewOut.model_validate(r) for r in reviews],
    )
