
from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from jwt import PyJWKClientConnectionError

from app.core import security
from app.core.config import Settings


def make_settings(**overrides) -> Settings:
    values = {
        "app_env": "development",
        "allow_dev_auth_fallback": False,
        "clerk_jwks_url": "https://example.com/.well-known/jwks.json",
        "clerk_issuer": "",
        "clerk_audience": "",
        "dev_user_id": "demo-user",
        "dev_user_email": "demo@example.com",
    }
    values.update(overrides)
    return Settings.model_construct(**values)


def make_request(headers: dict[str, str] | None = None):
    raw_headers = [
        (key.lower().encode(), value.encode())
        for key, value in (headers or {}).items()
    ]
    return security.Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/",
            "raw_path": b"/",
            "query_string": b"",
            "headers": raw_headers,
            "server": ("testserver", 80),
            "client": ("127.0.0.1", 12345),
            "root_path": "",
        }
    )


def make_credentials(token: str = "test-token"):
    return HTTPAuthorizationCredentials(
        scheme="Bearer",
        credentials=token,
    )


def assert_http_error(call, status_code: int, detail: str | None = None):
    with pytest.raises(HTTPException) as exc:
        call()

    assert exc.value.status_code == status_code
    if detail is not None:
        assert exc.value.detail == detail


def test_current_user_defaults():
    user = security.CurrentUser(user_id="user-1")

    assert user.user_id == "user-1"
    assert user.email == ""
    assert user.full_name == ""


def test_get_jwk_client_is_cached(monkeypatch):
    security._get_jwk_client.cache_clear()
    client = Mock()
    constructor = Mock(return_value=client)

    monkeypatch.setattr(security, "PyJWKClient", constructor)

    first = security._get_jwk_client("https://example.com/jwks")
    second = security._get_jwk_client("https://example.com/jwks")

    assert first is second
    constructor.assert_called_once_with(
        "https://example.com/jwks",
        cache_keys=True,
        lifespan=3600,
        timeout=5,
    )

    security._get_jwk_client.cache_clear()


def test_validate_auth_settings_allows_safe_development():
    security.validate_auth_settings(
        make_settings(
            app_env="development",
            allow_dev_auth_fallback=True,
            clerk_jwks_url="",
        )
    )


def test_validate_auth_settings_allows_safe_production():
    security.validate_auth_settings(
        make_settings(
            app_env="production",
            allow_dev_auth_fallback=False,
            clerk_jwks_url="https://example.com/jwks",
        )
    )


def test_validate_auth_settings_rejects_production_dev_fallback():
    settings = make_settings(
        app_env="production",
        allow_dev_auth_fallback=True,
    )

    with pytest.raises(RuntimeError, match="fallback must be disabled"):
        security.validate_auth_settings(settings)


def test_validate_auth_settings_requires_production_jwks():
    settings = make_settings(
        app_env="production",
        allow_dev_auth_fallback=False,
        clerk_jwks_url="",
    )

    with pytest.raises(RuntimeError, match="CLERK_JWKS_URL"):
        security.validate_auth_settings(settings)


def setup_jwk_mock(monkeypatch, payload):
    signing_key = SimpleNamespace(key="test-public-key")
    jwk_client = Mock()
    jwk_client.get_signing_key_from_jwt.return_value = signing_key

    monkeypatch.setattr(
        security,
        "_get_jwk_client",
        Mock(return_value=jwk_client),
    )
    decode = Mock(return_value=payload)
    monkeypatch.setattr(security.jwt, "decode", decode)

    return jwk_client, decode


def test_verify_clerk_token_success(monkeypatch):
    jwk_client, decode = setup_jwk_mock(
        monkeypatch,
        {
            "sub": "user-123",
            "email": "user@example.com",
            "name": "Test User",
        },
    )

    settings = make_settings(
        clerk_issuer="https://issuer.example.com",
        clerk_audience="documind",
    )

    user = security.verify_clerk_token("valid-token", settings)

    assert user.user_id == "user-123"
    assert user.email == "user@example.com"
    assert user.full_name == "Test User"

    jwk_client.get_signing_key_from_jwt.assert_called_once_with(
        "valid-token"
    )

    args, kwargs = decode.call_args
    assert args == ("valid-token", "test-public-key")
    assert kwargs["algorithms"] == ["RS256"]
    assert kwargs["issuer"] == "https://issuer.example.com"
    assert kwargs["audience"] == "documind"
    assert kwargs["options"]["require"] == ["exp", "sub"]
    assert kwargs["options"]["verify_signature"] is True
    assert kwargs["options"]["verify_exp"] is True
    assert kwargs["options"]["verify_nbf"] is True
    assert kwargs["options"]["verify_aud"] is True


def test_verify_clerk_token_without_optional_issuer_and_audience(
    monkeypatch,
):
    _, decode = setup_jwk_mock(
        monkeypatch,
        {"sub": "user-123"},
    )

    user = security.verify_clerk_token(
        "valid-token",
        make_settings(),
    )

    assert user.user_id == "user-123"
    _, kwargs = decode.call_args
    assert "issuer" not in kwargs
    assert "audience" not in kwargs
    assert kwargs["options"]["verify_aud"] is False


def test_verify_clerk_token_uses_primary_email_and_full_name(
    monkeypatch,
):
    setup_jwk_mock(
        monkeypatch,
        {
            "sub": "user-123",
            "primary_email": "primary@example.com",
            "full_name": "Full Name",
        },
    )

    user = security.verify_clerk_token(
        "valid-token",
        make_settings(),
    )

    assert user.email == "primary@example.com"
    assert user.full_name == "Full Name"


def test_verify_clerk_token_empty_email_and_name(monkeypatch):
    setup_jwk_mock(
        monkeypatch,
        {
            "sub": "user-123",
            "email": None,
            "name": None,
        },
    )

    user = security.verify_clerk_token(
        "valid-token",
        make_settings(),
    )

    assert user.email == ""
    assert user.full_name == ""


def test_verify_clerk_token_rejects_missing_jwks():
    assert_http_error(
        lambda: security.verify_clerk_token(
            "token",
            make_settings(clerk_jwks_url=""),
        ),
        503,
        "Authentication provider is not configured.",
    )


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"sub": None},
        {"sub": ""},
        {"sub": "   "},
        {"sub": 123},
    ],
)
def test_verify_clerk_token_rejects_invalid_subject(monkeypatch, payload):
    setup_jwk_mock(monkeypatch, payload)

    assert_http_error(
        lambda: security.verify_clerk_token(
            "token",
            make_settings(),
        ),
        401,
        "Invalid authentication token.",
    )


def test_verify_clerk_token_preserves_http_exception(monkeypatch):
    def raise_http_error(*args, **kwargs):
        raise HTTPException(status_code=418, detail="custom error")

    monkeypatch.setattr(
        security,
        "_get_jwk_client",
        Mock(side_effect=raise_http_error),
    )

    assert_http_error(
        lambda: security.verify_clerk_token(
            "token",
            make_settings(),
        ),
        418,
        "custom error",
    )


def test_verify_clerk_token_expired(monkeypatch):
    setup_jwk_mock(monkeypatch, {})

    monkeypatch.setattr(
        security.jwt,
        "decode",
        Mock(side_effect=jwt.ExpiredSignatureError("expired")),
    )

    assert_http_error(
        lambda: security.verify_clerk_token(
            "token",
            make_settings(),
        ),
        401,
        "Session token has expired.",
    )


def test_verify_clerk_token_invalid_jwt(monkeypatch):
    setup_jwk_mock(monkeypatch, {})

    monkeypatch.setattr(
        security.jwt,
        "decode",
        Mock(side_effect=jwt.InvalidTokenError("invalid")),
    )

    assert_http_error(
        lambda: security.verify_clerk_token(
            "token",
            make_settings(),
        ),
        401,
        "Invalid authentication token.",
    )


def test_verify_clerk_token_jwks_connection_error(monkeypatch):
    monkeypatch.setattr(
        security,
        "_get_jwk_client",
        Mock(side_effect=PyJWKClientConnectionError("offline")),
    )

    assert_http_error(
        lambda: security.verify_clerk_token(
            "token",
            make_settings(),
        ),
        503,
        "Authentication service temporarily unavailable.",
    )


@pytest.mark.parametrize(
    "error",
    [
        TimeoutError("timeout"),
        OSError("network error"),
    ],
)
def test_verify_clerk_token_network_errors(monkeypatch, error):
    monkeypatch.setattr(
        security,
        "_get_jwk_client",
        Mock(side_effect=error),
    )

    assert_http_error(
        lambda: security.verify_clerk_token(
            "token",
            make_settings(),
        ),
        503,
        "Authentication service temporarily unavailable.",
    )


def test_verify_clerk_token_unexpected_error(monkeypatch):
    monkeypatch.setattr(
        security,
        "_get_jwk_client",
        Mock(side_effect=ValueError("unexpected")),
    )

    assert_http_error(
        lambda: security.verify_clerk_token(
            "token",
            make_settings(),
        ),
        503,
        "Authentication service temporarily unavailable.",
    )


def test_get_current_user_valid_bearer_token(monkeypatch):
    expected_user = security.CurrentUser(
        user_id="user-123",
        email="user@example.com",
    )
    verify = Mock(return_value=expected_user)
    monkeypatch.setattr(security, "verify_clerk_token", verify)

    result = asyncio.run(
        security.get_current_user(
            make_request(),
            make_credentials("valid-token"),
            make_settings(),
        )
    )

    assert result == expected_user
    verify.assert_called_once_with(
        "valid-token",
        pytest.approx(make_settings()),
    )


def test_get_current_user_does_not_fallback_after_invalid_token(
    monkeypatch,
):
    error = HTTPException(status_code=401, detail="Invalid token")
    verify = Mock(side_effect=error)
    monkeypatch.setattr(security, "verify_clerk_token", verify)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            security.get_current_user(
                make_request(),
                make_credentials("invalid-token"),
                make_settings(
                    allow_dev_auth_fallback=True,
                ),
            )
        )

    assert exc.value.status_code == 401
    verify.assert_called_once()


def test_get_current_user_rejects_unsafe_production_config():
    settings = make_settings(
        app_env="production",
        allow_dev_auth_fallback=True,
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            security.get_current_user(
                make_request(),
                None,
                settings,
            )
        )

    assert exc.value.status_code == 503
    assert exc.value.detail == "Unsafe authentication configuration."


def test_get_current_user_ignores_development_header():
    settings = make_settings(
        allow_dev_auth_fallback=True,
        dev_user_id="default-user",
        dev_user_email="default@example.com",
    )

    result = asyncio.run(
        security.get_current_user(
            make_request({"X-Dev-User-Id": "header-user"}),
            None,
            settings,
        )
    )

    assert result.user_id == "default-user"
    assert result.email == "default@example.com"
    assert result.full_name == "Demo User"


def test_get_current_user_development_default_fallback():
    settings = make_settings(
        allow_dev_auth_fallback=True,
        dev_user_id="default-user",
    )

    result = asyncio.run(
        security.get_current_user(
            make_request(),
            None,
            settings,
        )
    )

    assert result.user_id == "default-user"


def test_get_current_user_rejects_empty_development_user():
    settings = make_settings(
        allow_dev_auth_fallback=True,
        dev_user_id="",
    )

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            security.get_current_user(
                make_request({"X-Dev-User-Id": ""}),
                None,
                settings,
            )
        )

    assert exc.value.status_code == 401
    assert exc.value.detail == "Development user ID is not configured."


def test_get_current_user_requires_authentication():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            security.get_current_user(
                make_request(),
                None,
                make_settings(),
            )
        )

    assert exc.value.status_code == 401
    assert exc.value.detail == "Authentication required."
    assert exc.value.headers == {"WWW-Authenticate": "Bearer"}
