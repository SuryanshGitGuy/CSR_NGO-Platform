from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password
from app.models import (
    NGOProfile,
    Organization,
    OrgType,
    User,
    UserRole,
    VerificationStatus,
)
from app.schemas.common import (
    AuthTokenResponse,
    OrganizationOut,
    RegisterOrgRequest,
    UserOut,
)
from app.services.audit import append_audit_log
from app.services.scoring import recompute_ngo_score_snapshot


def register_org_and_admin(
    db: Session, payload: RegisterOrgRequest
) -> AuthTokenResponse:
    if payload.org_type == OrgType.PLATFORM:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="PLATFORM organizations cannot be self-registered",
        )

    existing_email = db.execute(
        select(User).where(User.email == payload.email.lower())
    ).scalar_one_or_none()
    if existing_email is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Email is already registered",
        )

    existing_reg = db.execute(
        select(Organization).where(
            Organization.registration_cin_or_darpan
            == payload.registration_cin_or_darpan
        )
    ).scalar_one_or_none()
    if existing_reg is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Organization registration CIN/Darpan ID is already registered",
        )

    org = Organization(
        name=payload.organization_name,
        org_type=payload.org_type,
        registration_cin_or_darpan=payload.registration_cin_or_darpan,
        verification_status=VerificationStatus.PENDING,
    )
    db.add(org)
    db.flush()

    admin_role = (
        UserRole.COMPANY_ADMIN
        if payload.org_type == OrgType.COMPANY
        else UserRole.NGO_ADMIN
    )
    user = User(
        organization_id=org.id,
        full_name=payload.full_name,
        email=payload.email.lower(),
        password_hash=hash_password(payload.password),
        role=admin_role,
        is_active=True,
    )
    db.add(user)
    db.flush()

    if payload.org_type == OrgType.NGO and payload.ngo_profile is not None:
        if payload.ngo_profile.min_budget_inr > payload.ngo_profile.max_budget_inr:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="min_budget_inr cannot exceed max_budget_inr",
            )
        profile = NGOProfile(
            organization_id=org.id,
            summary=payload.ngo_profile.summary,
            sectors=[s.value for s in payload.ngo_profile.sectors],
            schedule_vii_clauses=payload.ngo_profile.schedule_vii_clauses,
            states_districts=payload.ngo_profile.states_districts,
            min_budget_inr=payload.ngo_profile.min_budget_inr,
            max_budget_inr=payload.ngo_profile.max_budget_inr,
            active_engagement_visibility=payload.ngo_profile.active_engagement_visibility,
        )
        db.add(profile)
        db.flush()

    if payload.org_type == OrgType.NGO:
        recompute_ngo_score_snapshot(db, org.id)

    append_audit_log(
        db,
        actor_user_id=user.id,
        action="ORG_REGISTERED",
        target_type="organization",
        target_id=str(org.id),
        payload={
            "org_type": org.org_type.value,
            "registration_cin_or_darpan": org.registration_cin_or_darpan,
            "admin_role": admin_role.value,
        },
    )
    db.commit()
    db.refresh(org)
    db.refresh(user)

    token = create_access_token(
        subject=str(user.id),
        organization_id=str(org.id),
        role=user.role,
    )
    return AuthTokenResponse(
        access_token=token,
        user=UserOut.model_validate(user),
        organization=OrganizationOut.model_validate(org),
    )
