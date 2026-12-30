from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, PLATFORM_ADMIN_ROLES, require_roles
from app.db.session import get_db
from app.models import Engagement, Evidence, Milestone, User, UserRole
from app.schemas.common import DuplicateCheckResultOut
from app.services.evidence_integrity import check_evidence_duplicates

router = APIRouter(prefix="/evidence", tags=["Evidence Integrity"])

_COMPANY_DUPLICATE_ROLES = frozenset(
    {UserRole.COMPANY_ADMIN, UserRole.CSR_MANAGER, UserRole.REVIEWER}
)


@router.get("/{evidence_id}/duplicates", response_model=DuplicateCheckResultOut)
def get_evidence_duplicates(
    evidence_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> DuplicateCheckResultOut:
    ev = db.get(Evidence, evidence_id)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Evidence not found",
        )

    milestone = db.get(Milestone, ev.milestone_id)
    eng = db.get(Engagement, milestone.engagement_id) if milestone is not None else None
    if eng is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Parent engagement not found",
        )

    is_platform = current_user.role in PLATFORM_ADMIN_ROLES
    is_authorized_company = (
        current_user.organization_id == eng.company_org_id
        and current_user.role in _COMPANY_DUPLICATE_ROLES
    )
    is_owning_ngo_admin = (
        current_user.organization_id == eng.ngo_org_id
        and current_user.role == UserRole.NGO_ADMIN
    )

    if not (is_platform or is_authorized_company or is_owning_ngo_admin):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Duplicate check access is restricted to platform verifiers/moderators and authorized engagement parties",
        )

    report = check_evidence_duplicates(db, evidence_id)
    return DuplicateCheckResultOut.model_validate(report)
