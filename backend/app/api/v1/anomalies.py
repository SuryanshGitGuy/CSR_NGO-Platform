from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.api.deps import PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import Review, User
from app.schemas.common import ModerationAnomalyItemOut, ReviewAnomalyResultOut
from app.services.review_anomaly import analyze_review_anomalies, list_flagged_reviews

router = APIRouter(tags=["Moderation & Anomalies"])


@router.get("/reviews/{review_id}/anomalies", response_model=ReviewAnomalyResultOut)
def get_review_anomalies(
    review_id: UUID,
    _current_user: User = Depends(require_roles(*PLATFORM_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> ReviewAnomalyResultOut:
    review = db.get(Review, review_id)
    if review is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Review not found",
        )
    report = analyze_review_anomalies(db, review_id)
    return ReviewAnomalyResultOut.model_validate(report)


@router.get("/moderation/anomalies", response_model=list[ModerationAnomalyItemOut])
def get_moderation_anomalies(
    limit: int = Query(default=50, ge=1, le=200),
    _current_user: User = Depends(require_roles(*PLATFORM_ADMIN_ROLES)),
    db: Session = Depends(get_db),
) -> list[ModerationAnomalyItemOut]:
    items = list_flagged_reviews(db, limit=limit)
    return [ModerationAnomalyItemOut.model_validate(item) for item in items]
