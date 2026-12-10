"""Shared API dependencies for authenticated routes."""

from dataclasses import dataclass
import logging
from uuid import UUID

from fastapi import Header, HTTPException, status
import jwt

from ..config import Settings
from ..security.tokens import TokenVerificationError, verify_supabase_token


logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CurrentUser:
    """Project-owned authenticated-user representation for routes and domain code."""

    id: UUID
    email: str | None


def _safe_token_metadata(token: str | None) -> tuple[dict[str, object], dict[str, object]]:
    """Return only the JWT fields that are safe and useful in 401 diagnostics."""
    if not token:
        return {}, {}
    try:
        header = jwt.get_unverified_header(token)
        claims = jwt.decode(
            token,
            options={"verify_signature": False, "verify_exp": False, "verify_aud": False, "verify_iss": False},
        )
    except (jwt.PyJWTError, ValueError):
        return {}, {}
    return (
        {key: header[key] for key in ("alg", "kid") if key in header},
        {key: claims[key] for key in ("iss", "aud", "exp") if key in claims},
    )


def _log_auth_failure(reason: str, token: str | None = None) -> None:
    header, claims = _safe_token_metadata(token)
    logger.warning("auth_401 reason=%s token_header=%s token_claims=%s", reason, header, claims)


def require_current_user(authorization: str | None = Header(default=None)) -> CurrentUser:
    """Require a valid Supabase Bearer access token."""
    if not authorization:
        _log_auth_failure("missing header")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        _log_auth_failure("malformed header")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header. Use Bearer <token>.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        claims = verify_supabase_token(token, Settings.from_environment())
        user_id = UUID(claims["sub"])
    except (TokenVerificationError, ValueError, KeyError) as error:
        reason = error.reason if isinstance(error, TokenVerificationError) else "missing sub"
        _log_auth_failure(reason, token)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired access token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    email = claims.get("email")
    return CurrentUser(id=user_id, email=email if isinstance(email, str) else None)
