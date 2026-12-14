from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, require_roles
from app.db.session import get_db
from app.models import (
    Document,
    NGOProfile,
    Organization,
    OrgType,
    User,
    UserRole,
)
from app.schemas.common import (
    AuthTokenResponse,
    DocumentDetailOut,
    DocumentSummaryOut,
    NGOProfileInput,
    NGOProfileOut,
    OrganizationOut,
    RegisterOrgRequest,
)
from app.services.audit import append_audit_log
from app.services.onboarding import register_org_and_admin

router = APIRouter(prefix="/orgs", tags=["Organizations"])


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_org(
    payload: RegisterOrgRequest,
    db: Session = Depends(get_db),
) -> AuthTokenResponse:
    return register_org_and_admin(db, payload)


@router.put("/ngo-profile", response_model=NGOProfileOut)
def upsert_ngo_profile(
    payload: NGOProfileInput,
    current_user: User = Depends(require_roles(UserRole.NGO_ADMIN)),
    db: Session = Depends(get_db),
) -> NGOProfileOut:
    org = db.get(Organization, current_user.organization_id)
    if org is None or org.org_type != OrgType.NGO:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only NGO organizations can maintain an NGO profile",
        )
    if payload.min_budget_inr > payload.max_budget_inr:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="min_budget_inr cannot exceed max_budget_inr",
        )

    profile = db.execute(
        select(NGOProfile).where(NGOProfile.organization_id == org.id)
    ).scalar_one_or_none()

    if profile is None:
        profile = NGOProfile(
            organization_id=org.id,
            summary=payload.summary,
            sectors=[s.value for s in payload.sectors],
            schedule_vii_clauses=payload.schedule_vii_clauses,
            states_districts=payload.states_districts,
            min_budget_inr=payload.min_budget_inr,
            max_budget_inr=payload.max_budget_inr,
            active_engagement_visibility=payload.active_engagement_visibility,
        )
        db.add(profile)
    else:
        profile.summary = payload.summary
        profile.sectors = [s.value for s in payload.sectors]
        profile.schedule_vii_clauses = payload.schedule_vii_clauses
        profile.states_districts = payload.states_districts
        profile.min_budget_inr = payload.min_budget_inr
        profile.max_budget_inr = payload.max_budget_inr
        profile.active_engagement_visibility = payload.active_engagement_visibility

    db.flush()
    append_audit_log(
        db,
        actor_user_id=current_user.id,
        action="NGO_PROFILE_UPDATED",
        target_type="ngo_profile",
        target_id=str(profile.id),
        payload={"organization_id": str(org.id), "sectors": profile.sectors},
    )
    db.commit()
    db.refresh(profile)
    return NGOProfileOut.model_validate(profile)


@router.get("/{org_id}", response_model=OrganizationOut)
def get_organization(
    org_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> OrganizationOut:
    org = db.get(Organization, org_id)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )
    return OrganizationOut.model_validate(org)


@router.get(
    "/{org_id}/documents",
    response_model=list[DocumentDetailOut] | list[DocumentSummaryOut],
)
def list_organization_documents(
    org_id: UUID,
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> list[DocumentDetailOut] | list[DocumentSummaryOut]:
    """Tiered document visibility: owning org admins & PLATFORM_VERIFIER see full detail; others see summary only."""
    org = db.get(Organization, org_id)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Organization not found",
        )

    docs = db.execute(
        select(Document)
        .where(Document.organization_id == org_id)
        .order_by(Document.created_at.desc())
    ).scalars().all()

    can_see_full = (
        current_user.role == UserRole.PLATFORM_VERIFIER
        or (
            current_user.organization_id == org_id
            and current_user.role in (UserRole.NGO_ADMIN, UserRole.COMPANY_ADMIN)
        )
    )
    if can_see_full:
        return [DocumentDetailOut.model_validate(d) for d in docs]
    return [DocumentSummaryOut.model_validate(d) for d in docs]
