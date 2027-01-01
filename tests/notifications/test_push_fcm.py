"""Invio FCM HTTP v1."""

from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from config.settings import Settings, get_settings
from notifications.services import push as push_mod
from notifications.services.push import parse_service_account, reset_fcm_token_cache


def _rsa_pem() -> str:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


def _account_json(*, project_id: str = "tabapp-2d78a") -> str:
    return json.dumps(
        {
            "type": "service_account",
            "project_id": project_id,
            "private_key": _rsa_pem(),
            "client_email": "firebase-adminsdk@tabapp-2d78a.iam.gserviceaccount.com",
            "token_uri": "https://oauth2.googleapis.com/token",
        }
    )


def test_parse_service_account_accepts_json_object() -> None:
    parsed = parse_service_account(_account_json())
    assert parsed is not None
    assert parsed["project_id"] == "tabapp-2d78a"


def test_parse_service_account_rejects_legacy_key() -> None:
    assert parse_service_account("AAAA-legacy-server-key") is None


@pytest.fixture
def fcm_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    get_settings.cache_clear()
    reset_fcm_token_cache()
    settings = Settings(
        fcm_project_id="tabapp-2d78a",
        fcm_service_account_json=_account_json(),
    )
    monkeypatch.setattr(push_mod, "get_settings", lambda: settings)
    yield settings
    reset_fcm_token_cache()
    get_settings.cache_clear()


@pytest.mark.asyncio
async def test_send_skips_when_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    reset_fcm_token_cache()
    settings = Settings(fcm_project_id="", fcm_service_account_json="")
    monkeypatch.setattr(push_mod, "get_settings", lambda: settings)
    called = False

    class _Boom:
        def __init__(self, *args: object, **kwargs: object) -> None:
            nonlocal called
            called = True

    monkeypatch.setattr(push_mod.httpx, "AsyncClient", _Boom)
    stale = await push_mod._send_fcm(
        token="device-token-value",
        title="Ciao",
        body="Mondo",
        data={"type": "welcome"},
    )
    assert stale is False
    assert called is False


@pytest.mark.asyncio
async def test_send_uses_fcm_v1(
    monkeypatch: pytest.MonkeyPatch,
    fcm_settings: Settings,
) -> None:
    del fcm_settings
    requests: list[tuple[str, dict[str, Any] | None, dict[str, str] | None]] = []

    class _Client:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> _Client:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(
            self,
            url: str,
            *,
            headers: dict[str, str] | None = None,
            json: dict[str, Any] | None = None,
            data: dict[str, str] | None = None,
        ) -> httpx.Response:
            requests.append((url, json, data))
            request = httpx.Request("POST", url)
            if url == "https://oauth2.googleapis.com/token":
                return httpx.Response(
                    200,
                    json={"access_token": "ya29.test", "expires_in": 3600},
                    request=request,
                )
            return httpx.Response(
                200,
                json={"name": "projects/tabapp-2d78a/messages/1"},
                request=request,
            )

    monkeypatch.setattr(push_mod.httpx, "AsyncClient", _Client)
    stale = await push_mod._send_fcm(
        token="device-token-value",
        title="Invito a un TAB",
        body="Elena ti ha invitato",
        data={"type": "tab_invite", "deep_link": "/groups/1"},
    )
    assert stale is False
    assert requests[0][0] == "https://oauth2.googleapis.com/token"
    assert requests[0][2] is not None
    assert requests[0][2]["grant_type"] == "urn:ietf:params:oauth:grant-type:jwt-bearer"
    send_url, payload, _ = requests[1]
    assert send_url == "https://fcm.googleapis.com/v1/projects/tabapp-2d78a/messages:send"
    assert payload is not None
    message = payload["message"]
    assert message["token"] == "device-token-value"
    assert message["notification"]["title"] == "Invito a un TAB"
    assert message["data"]["type"] == "tab_invite"
    assert message["apns"]["payload"]["aps"]["sound"] == "default"


@pytest.mark.asyncio
async def test_send_marks_unregistered_token(
    monkeypatch: pytest.MonkeyPatch,
    fcm_settings: Settings,
) -> None:
    del fcm_settings

    class _Client:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> _Client:
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(
            self,
            url: str,
            *,
            headers: dict[str, str] | None = None,
            json: dict[str, Any] | None = None,
            data: dict[str, str] | None = None,
        ) -> httpx.Response:
            del headers, json, data
            request = httpx.Request("POST", url)
            if url == "https://oauth2.googleapis.com/token":
                return httpx.Response(
                    200,
                    json={"access_token": "ya29.test", "expires_in": 3600},
                    request=request,
                )
            return httpx.Response(
                404,
                json={
                    "error": {
                        "code": 404,
                        "status": "NOT_FOUND",
                        "details": [{"errorCode": "UNREGISTERED"}],
                    }
                },
                request=request,
            )

    monkeypatch.setattr(push_mod.httpx, "AsyncClient", _Client)
    stale = await push_mod._send_fcm(
        token="expired-device-token",
        title="Ciao",
        body="Mondo",
        data={"type": "welcome"},
    )
    assert stale is True
