from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import (
    Engagement,
    EngagementStatus,
    MetricSet,
    Review,
    ReviewState,
    User,
    UserRole,
    VisibilityLevel,
)
from app.schemas.common import (
    ReviewAnomalyResultOut,
    ReviewCreateRequest,
    ReviewOut,
    ReviewSubmitResultOut,
    ScoreSnapshotOut,
)
from app.services.audit import append_audit_log
from app.services.review_anomaly import analyze_review_anomalies
from app.services.scoring import compute_review_score, recompute_ngo_score_snapshot

router = APIRouter(prefix="/engagements", tags=["Reviews"])


@router.post(
    "/{engagement_id}/reviews",
    response_model=ReviewSubmitResultOut,
    status_code=status.HTTP_201_CREATED,
)
def submit_review(
    engagement_id: UUID,
    payload: ReviewCreateRequest,
    current_user: User = Depends(
        require_roles(UserRole.COMPANY_ADMIN, UserRole.REVIEWER)
    ),
    db: Session = Depends(get_db),
) -> ReviewSubmitResultOut:
    eng = db.get(Engagement, engagement_id)
    if eng is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Engagement not found",
        )

    if current_user.organization_id != eng.company_org_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only the engaging company's COMPANY_ADMIN or REVIEWER can submit a review",
        )

    if eng.status not in (
        EngagementStatus.COMPLETED,
        EngagementStatus.FINAL_REVIEW,
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Reviews can only be submitted on COMPLETED engagements (current status: '{eng.status.value}')",
        )

    metric_set = db.get(MetricSet, payload.metric_version)
    if metric_set is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"MetricSet '{payload.metric_version}' not found",
        )

    try:
        computed_score = compute_review_score(
            payload.core_scores,
            payload.sector_scores,
            eng.sector,
            metric_set,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    existing_reviews = db.execute(
        select(Review)
        .where(Review.engagement_id == eng.id)
        .order_by(Review.version_number.desc())
    ).scalars().all()

    next_version = (existing_reviews[0].version_number + 1) if existing_reviews else 1
    for prev in existing_reviews:
        if prev.state != ReviewState.SUPERSEDED:
            prev.state = ReviewState.SUPERSEDED

    review = Review(
        engagement_id=eng.id,
        submitted_by=current_user.id,
        metric_version=metric_set.version,
        version_number=next_version,
        core_scores=payload.core_scores,
        sector_scores=payload.sector_scores,
        computed_score=computed_score,
        narrative_strengths=payload.narrative_strengths,
        narrative_weaknesses=payload.narrative_weaknesses,
        state=ReviewState.PUBLISHED,
    )
    db.add(review)
    db.flush()

    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="REVIEW_SUBMITTED",
        target_type="review",
        target_id=str(review.id),
        payload={
            "engagement_id": str(eng.id),
            "ngo_org_id": str(eng.ngo_org_id),
            "metric_version": metric_set.version,
            "version_number": next_version,
            "computed_score": computed_score,
        },
    )

    snapshot = recompute_ngo_score_snapshot(
        db, eng.ngo_org_id, metric_version=metric_set.version
    )

    anomaly_report = analyze_review_anomalies(db, review.id)
    if anomaly_report["is_flagged"]:
        append_audit_log(
            db,
            actor_user_id=current_user.id,
            action="REVIEW_ANOMALY_FLAGGED",
            target_type="review",
            target_id=str(review.id),
            payload={
                "severity": anomaly_report["severity"],
                "flag_types": [f["flag_type"] for f in anomaly_report["flags"]],
                "flag_count": anomaly_report["flag_count"],
            },
        )

    db.commit()
    db.refresh(review)
    db.refresh(snapshot)

    return ReviewSubmitResultOut(
        review=ReviewOut.model_validate(review),
        latest_score=ScoreSnapshotOut.model_validate(snapshot),
        anomaly_check=ReviewAnomalyResultOut.model_validate(anomaly_report),
    )


@router.get("/{engagement_id}/reviews", response_model=list[ReviewOut])
def list_engagement_reviews(
    engagement_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> list[ReviewOut]:
    eng = db.get(Engagement, engagement_id)
    if eng is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Engagement not found",
        )
    if (
        eng.visibility == VisibilityLevel.PRIVATE
        and current_user.role not in PLATFORM_ADMIN_ROLES
        and current_user.organization_id not in (eng.company_org_id, eng.ngo_org_id)
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Reviews for private engagement are restricted to participants",
        )

    rows = db.execute(
        select(Review)
        .where(Review.engagement_id == eng.id)
        .order_by(Review.version_number.desc())
    ).scalars().all()
    return [ReviewOut.model_validate(r) for r in rows]
