from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, get_current_user, require_roles
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models import Organization, OrgType, User, UserRole, VerificationStatus
from app.schemas.common import (
    AuthTokenResponse,
    LoginRequest,
    OrganizationOut,
    RegisterOrgRequest,
    UserOut,
)
from app.services.audit import append_audit_log

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=AuthTokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> AuthTokenResponse:
    user = db.execute(
        select(User).where(User.email == payload.email.lower())
    ).scalar_one_or_none()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User account is inactive",
        )

    org = db.get(Organization, user.organization_id)
    if org is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Associated organization missing",
        )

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


@router.post(
    "/register",
    response_model=AuthTokenResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_organization(
    payload: RegisterOrgRequest,
    db: Session = Depends(get_db),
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

    append_audit_log(
        db,
        actor_user_id=user.id,
        action="ORG_REGISTERED",
        target_type="organization",
        target_id=str(org.id),
        payload={
            "org_type": org.org_type.value,
            "registration_cin_or_darpan": org.registration_cin_or_darpan,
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


@router.get("/me", response_model=dict)
def get_me(
    current_user: User = Depends(require_roles(*ALL_ROLES)),
    db: Session = Depends(get_db),
) -> dict:
    org = db.get(Organization, current_user.organization_id)
    return {
        "user": UserOut.model_validate(current_user),
        "organization": OrganizationOut.model_validate(org) if org else None,
    }
