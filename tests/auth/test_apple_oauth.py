from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)

from services.apple_oauth import AppleOAuthService


def _pem() -> str:
    key = ec.generate_private_key(ec.SECP256R1())
    return key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption()).decode()


def _settings(**overrides: object) -> SimpleNamespace:
    values = {
        "apple_oauth_client_id": "com.tab.service",
        "apple_oauth_team_id": "TEAMID1234",
        "apple_oauth_key_id": "KEYID12345",
        "apple_oauth_private_key": _pem(),
        "apple_oauth_redirect_uri": "http://127.0.0.1:8000/api/v1/auth/apple/callback",
        "apple_oauth_frontend_callback_url": "http://localhost:3000/auth/apple/callback",
        "apple_oauth_state_expire_minutes": 10,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_apple_oauth_not_configured_without_secrets() -> None:
    service = AppleOAuthService(
        settings=_settings(
            apple_oauth_client_id="",
            apple_oauth_team_id="",
            apple_oauth_key_id="",
            apple_oauth_private_key="",
        )
    )
    assert service.is_configured is False


def test_apple_authorize_url_uses_form_post() -> None:
    service = AppleOAuthService(settings=_settings())
    payload = service.build_authorize_payload()
    assert payload.authorization_url.startswith("https://appleid.apple.com/auth/authorize?")
    assert "response_mode=form_post" in payload.authorization_url
    assert "client_id=com.tab.service" in payload.authorization_url
    assert payload.state


def test_apple_client_secret_is_jwt() -> None:
    service = AppleOAuthService(settings=_settings())
    secret = service.create_client_secret()
    assert secret.count(".") == 2


def test_apple_parses_name_from_first_authorize_form() -> None:
    service = AppleOAuthService(settings=_settings())
    profile = service._parse_user_profile(
        {"sub": "apple-sub", "email": "ada@example.com", "email_verified": "true"},
        user_form='{"name":{"firstName":"Ada","lastName":"Lovelace"}}',
    )
    assert profile.sub == "apple-sub"
    assert profile.email == "ada@example.com"
    assert profile.given_name == "Ada"
    assert profile.family_name == "Lovelace"


def test_apple_profile_requires_email() -> None:
    service = AppleOAuthService(settings=_settings())
    with pytest.raises(Exception, match="missing sub or email"):
        service._parse_user_profile({"sub": "apple-sub"})
