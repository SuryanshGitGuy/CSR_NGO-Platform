from typing import Callable

import jwt
from fastapi import Request
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.security import TokenPayload, decode_access_token
from app.models.enums import UserRole


class RBACAuthMiddleware(BaseHTTPMiddleware):
    """Extracts and validates JWT Bearer claims onto request.state.

    Route-level role policies are enforced via `require_roles(...)` dependencies,
    while optional path-prefix role rules can also be checked at middleware level.
    """

    def __init__(
        self,
        app,
        protected_prefixes: dict[str, tuple[UserRole, ...]] | None = None,
    ) -> None:
        super().__init__(app)
        self.protected_prefixes = protected_prefixes or {}

    async def dispatch(self, request: Request, call_next: Callable):
        request.state.auth_claims = None
        auth_header = request.headers.get("Authorization")

        if auth_header:
            scheme, _, token = auth_header.partition(" ")
            if scheme.lower() != "bearer" or not token:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Invalid authorization header format"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            try:
                claims: TokenPayload = decode_access_token(token.strip())
                request.state.auth_claims = claims
            except jwt.ExpiredSignatureError:
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Token has expired"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            except (jwt.InvalidTokenError, ValueError):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Could not validate credentials"},
                    headers={"WWW-Authenticate": "Bearer"},
                )

        path = request.url.path
        for prefix, allowed_roles in self.protected_prefixes.items():
            if path.startswith(prefix):
                claims = request.state.auth_claims
                if claims is None:
                    return JSONResponse(
                        status_code=401,
                        content={"detail": "Authentication required"},
                        headers={"WWW-Authenticate": "Bearer"},
                    )
                if claims.role not in allowed_roles:
                    return JSONResponse(
                        status_code=403,
                        content={
                            "detail": (
                                f"Role '{claims.role.value}' is not authorized for this resource"
                            )
                        },
                    )

        return await call_next(request)
