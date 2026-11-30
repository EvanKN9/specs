"""Supabase asymmetric JWT verification boundary."""

from functools import lru_cache
from typing import Any

import jwt
from jwt import PyJWKClient
from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    InvalidTokenError,
    MissingRequiredClaimError,
    PyJWKClientConnectionError,
    PyJWKClientError,
)

from ..config import Settings

ALLOWED_ALGORITHMS = frozenset({"RS256", "ES256"})
JWKS_TIMEOUT_SECONDS = 5
JWKS_CACHE_LIFESPAN_SECONDS = 300
JWKS_MAX_CACHED_KEYS = 16


class TokenVerificationError(ValueError):
    """Raised when an access token cannot be trusted."""

    def __init__(self, reason: str) -> None:
        super().__init__("Invalid or expired access token.")
        self.reason = reason


class SupabaseTokenVerifier:
    """Verify Supabase access tokens using the project's published JWKS."""

    def __init__(self, settings: Settings, jwk_client: PyJWKClient | None = None) -> None:
        self.issuer = settings.supabase_issuer
        self.audience = settings.supabase_jwt_audience
        self.jwk_client = jwk_client or PyJWKClient(
            settings.supabase_jwks_url,
            cache_keys=True,
            cache_jwk_set=True,
            lifespan=JWKS_CACHE_LIFESPAN_SECONDS,
            max_cached_keys=JWKS_MAX_CACHED_KEYS,
            timeout=JWKS_TIMEOUT_SECONDS,
        )

    def verify(self, token: str) -> dict[str, Any]:
        """Validate signature, issuer, audience, expiry, and subject."""
        try:
            header = jwt.get_unverified_header(token)
            algorithm = header.get("alg")
            if algorithm not in ALLOWED_ALGORITHMS:
                raise TokenVerificationError("signature invalid")
            signing_key = self.jwk_client.get_signing_key_from_jwt(token)
            if getattr(signing_key, "algorithm_name", None) != algorithm:
                raise TokenVerificationError("signature invalid")
            claims = jwt.decode(
                token,
                signing_key.key,
                # This must remain an application-owned fixed allowlist. Do not
                # derive it from the untrusted JWT header.
                algorithms=sorted(ALLOWED_ALGORITHMS),
                audience=self.audience,
                issuer=self.issuer,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except TokenVerificationError:
            raise
        except PyJWKClientConnectionError as error:
            raise TokenVerificationError("JWKS fetch failed") from error
        except PyJWKClientError as error:
            raise TokenVerificationError("unknown key id") from error
        except ExpiredSignatureError as error:
            raise TokenVerificationError("expired") from error
        except InvalidIssuerError as error:
            raise TokenVerificationError("issuer mismatch") from error
        except InvalidAudienceError as error:
            raise TokenVerificationError("audience mismatch") from error
        except MissingRequiredClaimError as error:
            reason = "missing sub" if error.claim == "sub" else "signature invalid"
            raise TokenVerificationError(reason) from error
        except (InvalidSignatureError, InvalidTokenError, ValueError) as error:
            raise TokenVerificationError("signature invalid") from error
        if not isinstance(claims.get("sub"), str) or not claims["sub"]:
            raise TokenVerificationError("missing sub")
        return claims


@lru_cache(maxsize=8)
def _get_verifier(supabase_url: str, audience: str) -> SupabaseTokenVerifier:
    settings = Settings(
        app_name="SPECS API",
        api_v1_prefix="/api/v1",
        frontend_origins=[],
        database_url=None,
        supabase_url=supabase_url,
        supabase_jwt_audience=audience,
    )
    return SupabaseTokenVerifier(settings)


def verify_supabase_token(token: str, settings: Settings) -> dict[str, Any]:
    """Verify a token with a cached verifier for the configured Supabase project."""
    if not settings.supabase_url:
        raise TokenVerificationError("JWKS fetch failed")
    return _get_verifier(settings.supabase_url, settings.supabase_jwt_audience).verify(token)
