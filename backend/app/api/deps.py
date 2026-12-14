import uuid
from typing import Callable

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.security import TokenPayload, decode_access_token
from app.db.session import get_db
from app.models import User, UserRole

bearer_scheme = HTTPBearer(auto_error=False)

COMPANY_ROLES: tuple[UserRole, ...] = (
    UserRole.COMPANY_ADMIN,
    UserRole.CSR_MANAGER,
    UserRole.REVIEWER,
    UserRole.VIEWER,
)
COMPANY_WRITE_ROLES: tuple[UserRole, ...] = (
    UserRole.COMPANY_ADMIN,
    UserRole.CSR_MANAGER,
)
REVIEW_SUBMIT_ROLES: tuple[UserRole, ...] = (
    UserRole.COMPANY_ADMIN,
    UserRole.CSR_MANAGER,
    UserRole.REVIEWER,
)
NGO_ROLES: tuple[UserRole, ...] = (
    UserRole.NGO_ADMIN,
    UserRole.NGO_USER,
)
PLATFORM_ADMIN_ROLES: tuple[UserRole, ...] = (
    UserRole.PLATFORM_VERIFIER,
    UserRole.MODERATOR,
)
ALL_ROLES: tuple[UserRole, ...] = tuple(UserRole)


def get_current_claims(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> TokenPayload:
    cached = getattr(request.state, "auth_claims", None)
    if isinstance(cached, TokenPayload):
        return cached

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        return decode_access_token(credentials.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Could not validate credentials",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


def get_current_user(
    claims: TokenPayload = Depends(get_current_claims),
    db: Session = Depends(get_db),
) -> User:
    try:
        user_id = uuid.UUID(claims.sub)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token subject",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Inactive or non-existent user",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if user.role != claims.role:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token role no longer matches user record",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_optional_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User | None:
    cached = getattr(request.state, "auth_claims", None)
    if cached is None and credentials is None:
        return None
    claims = get_current_claims(request, credentials)
    return get_current_user(claims, db)


def require_roles(*allowed_roles: UserRole) -> Callable[[User], User]:
    allowed_set = set(allowed_roles)

    def _role_guard(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_set:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=(
                    f"Access denied for role '{current_user.role.value}'. "
                    f"Allowed roles: {[r.value for r in allowed_roles]}"
                ),
            )
        return current_user

    return _role_guard
