from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import ALL_ROLES, require_roles
from app.core.security import create_access_token, verify_password
from app.db.session import get_db
from app.models import Organization, User
from app.schemas.common import (
    AuthTokenResponse,
    LoginRequest,
    OrganizationOut,
    RegisterOrgRequest,
    UserOut,
)
from app.services.onboarding import register_org_and_admin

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
    return register_org_and_admin(db, payload)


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
