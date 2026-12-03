
from __future__ import annotations

import logging
from functools import lru_cache
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient, PyJWKClientConnectionError
from pydantic import BaseModel

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)
bearer_scheme = HTTPBearer(auto_error=False)


class CurrentUser(BaseModel):
    """Authenticated user identity extracted from verified Clerk JWT."""

    user_id: str
    email: str = ""
    full_name: str = ""


@lru_cache(maxsize=4)
def _get_jwk_client(jwks_url: str) -> PyJWKClient:
    return PyJWKClient(
        jwks_url,
        cache_keys=True,
        lifespan=3600,
        timeout=5,
    )


def validate_auth_settings(settings: Settings) -> None:
    """Reject unsafe authentication configuration."""
    if settings.app_env.lower() == "production":
        if settings.allow_dev_auth_fallback:
            raise RuntimeError(
                "Development authentication fallback must be disabled "
                "in production."
            )

        if not settings.clerk_jwks_url:
            raise RuntimeError(
                "CLERK_JWKS_URL must be configured in production."
            )


def verify_clerk_token(token: str, settings: Settings) -> CurrentUser:
    """Verify a Clerk-issued JWT using JWKS."""
    if not settings.clerk_jwks_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication provider is not configured.",
        )

    try:
        jwk_client = _get_jwk_client(settings.clerk_jwks_url)
        signing_key = jwk_client.get_signing_key_from_jwt(token)

        decode_kwargs: dict[str, object] = {
            "algorithms": ["RS256"],
            "options": {
                "verify_signature": True,
                "verify_exp": True,
                "verify_nbf": True,
                "verify_aud": bool(settings.clerk_audience),
                "require": ["exp", "sub"],
            },
        }

        if settings.clerk_issuer:
            decode_kwargs["issuer"] = settings.clerk_issuer

        if settings.clerk_audience:
            decode_kwargs["audience"] = settings.clerk_audience

        payload = jwt.decode(token, signing_key.key, **decode_kwargs)

        user_id = payload.get("sub")
        if not isinstance(user_id, str) or not user_id.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token.",
            )

        email = str(payload.get("email") or payload.get("primary_email") or "")
        name = str(payload.get("name") or payload.get("full_name") or "")

        return CurrentUser(
            user_id=user_id,
            email=email,
            full_name=name,
        )

    except HTTPException:
        raise

    except jwt.ExpiredSignatureError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session token has expired.",
        ) from exc

    # Catch JWKS/network failures before the broader PyJWTError handler.
    except (PyJWKClientConnectionError, TimeoutError, OSError) as exc:
        logger.error(
            "Authentication JWKS service unavailable: %s",
            type(exc).__name__,
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable.",
        ) from exc

    except jwt.PyJWTError as exc:
        logger.warning("JWT verification failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
        ) from exc

    except Exception as exc:
        logger.exception("Unexpected authentication verification error")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable.",
        ) from exc


async def get_current_user(
    request: Request,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    settings: Annotated[Settings, Depends(get_settings)],
) -> CurrentUser:
    """FastAPI dependency returning the authenticated user."""

    # Never allow development authentication in production.
    if settings.app_env.lower() == "production":
        if settings.allow_dev_auth_fallback:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Unsafe authentication configuration.",
            )

    # If a Bearer token is supplied, it must be valid.
    # Never fall back to a demo user after token verification fails.
    if credentials and credentials.credentials:
        return verify_clerk_token(credentials.credentials, settings)

    # Explicit local development fallback.
    if (
        settings.allow_dev_auth_fallback
        and settings.app_env.lower() != "production"
    ):
        header_user = request.headers.get("X-Dev-User-Id")
        user_id = header_user or settings.dev_user_id

        if not user_id.strip():
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Development user ID is not configured.",
            )

        return CurrentUser(
            user_id=user_id,
            email=settings.dev_user_email,
            full_name="Demo User",
        )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Authentication required.",
        headers={"WWW-Authenticate": "Bearer"},
    )
