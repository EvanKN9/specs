"""Shared API dependencies for authenticated routes."""

from dataclasses import dataclass
from uuid import UUID

from fastapi import Header, HTTPException, status

from ..config import Settings
from ..security.tokens import TokenVerificationError, verify_supabase_token


@dataclass(frozen=True)
class CurrentUser:
    """Project-owned authenticated-user representation for routes and domain code."""

    id: UUID
    email: str | None


def require_current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    """Require a valid Supabase Bearer access token."""
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header. Use Bearer <token>.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = verify_supabase_token(token, Settings.from_environment())
        user_id = UUID(claims["sub"])
    except (TokenVerificationError, ValueError, KeyError) as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    email = claims.get("email")
    return CurrentUser(id=user_id, email=email if isinstance(email, str) else None)
