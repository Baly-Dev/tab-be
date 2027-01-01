"""Invio push FCM HTTP v1."""

from __future__ import annotations

import asyncio
import json
import logging
import time
import uuid
from typing import Any

import httpx
import jwt
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from config.constants import NotificationType
from core.models.profile import CoreProfile
from core.utils.communication_prefs import allows_push
from notifications.models.push_device import PushDevice
from notifications.services.copy import render_push_copy

logger = logging.getLogger(__name__)

_FCM_SCOPE = "https://www.googleapis.com/auth/firebase.messaging"
_TOKEN_URL = "https://oauth2.googleapis.com/token"
_TOKEN_SKEW_SECONDS = 60
_DEAD_TOKEN_CODES = frozenset({"UNREGISTERED"})

_access_token: str | None = None
_access_token_expires_at: float = 0.0
_token_lock = asyncio.Lock()


async def list_tokens_for_user(db: AsyncSession, user_id: uuid.UUID) -> list[PushDevice]:
    return list(
        (
            await db.scalars(select(PushDevice).where(PushDevice.user_id == user_id))
        ).all()
    )


async def send_push_to_user(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    notification_type: NotificationType,
    payload: dict[str, Any],
) -> None:
    """Invia push a tutti i device registrati dell'utente."""
    profile = await db.get(CoreProfile, user_id)
    if not allows_push(profile, alert_type=notification_type.value):
        logger.info(
            "push.skip user_pref user_id=%s type=%s",
            user_id,
            notification_type.value,
        )
        return
    devices = await list_tokens_for_user(db, user_id)
    if not devices:
        return
    for device in devices:
        title, body = render_push_copy(
            notification_type,
            payload,
            locale=device.locale,
        )
        stale = await _send_fcm(
            token=device.token,
            title=title,
            body=body,
            data={
                "type": notification_type.value,
                "deep_link": str(payload.get("deep_link") or ""),
                "title": title,
                "body": body,
                "share_code": str(payload.get("share_code") or ""),
            },
        )
        if stale:
            await db.delete(device)


def parse_service_account(raw: str) -> dict[str, Any] | None:
    """Decodifica il JSON del service account. None se assente o invalido."""
    text = raw.strip()
    if not text:
        return None
    if (text.startswith("'") and text.endswith("'")) or (
        text.startswith('"') and text.endswith('"') and not text.startswith("{")
    ):
        text = text[1:-1].strip()
    try:
        parsed: object = json.loads(text)
    except json.JSONDecodeError:
        logger.warning("push.fcm_invalid_service_account_json")
        return None
    if isinstance(parsed, str):
        try:
            parsed = json.loads(parsed)
        except json.JSONDecodeError:
            logger.warning("push.fcm_invalid_service_account_json")
            return None
    if not isinstance(parsed, dict):
        logger.warning("push.fcm_invalid_service_account_json")
        return None
    email = str(parsed.get("client_email") or "").strip()
    private_key = str(parsed.get("private_key") or "").strip()
    if not email or not private_key:
        logger.warning("push.fcm_incomplete_service_account")
        return None
    return parsed


def reset_fcm_token_cache() -> None:
    """Svuota il token OAuth in cache (test)."""
    global _access_token, _access_token_expires_at
    _access_token = None
    _access_token_expires_at = 0.0


def _fcm_config() -> tuple[str, dict[str, Any]] | None:
    settings = get_settings()
    account = parse_service_account(settings.fcm_service_account_json)
    if account is None:
        return None
    project_id = settings.fcm_project_id.strip() or str(account.get("project_id") or "").strip()
    if not project_id:
        logger.warning("push.fcm_missing_project_id")
        return None
    return project_id, account


async def _send_fcm(
    *,
    token: str,
    title: str,
    body: str,
    data: dict[str, str],
) -> bool:
    """Invia un messaggio FCM. True se il token device non è più valido."""
    config = _fcm_config()
    if config is None:
        logger.info("push.skip fcm_unconfigured title=%s", title)
        return False
    project_id, account = config
    url = f"https://fcm.googleapis.com/v1/projects/{project_id}/messages:send"
    message = {
        "message": {
            "token": token,
            "notification": {"title": title, "body": body},
            "data": data,
            "android": {"priority": "high"},
            "apns": {
                "headers": {"apns-priority": "10"},
                "payload": {"aps": {"sound": "default"}},
            },
        }
    }
    try:
        access_token = await _google_access_token(account)
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                url,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                },
                json=message,
            )
            if response.status_code == 401:
                reset_fcm_token_cache()
                access_token = await _google_access_token(account)
                response = await client.post(
                    url,
                    headers={
                        "Authorization": f"Bearer {access_token}",
                        "Content-Type": "application/json",
                    },
                    json=message,
                )
        if response.status_code >= 400:
            logger.warning(
                "push.fcm_failed status=%s body=%s token_prefix=%s",
                response.status_code,
                response.text[:200],
                token[:12],
            )
            return _is_dead_token(response)
        return False
    except Exception:
        logger.exception("push.fcm_error token_prefix=%s", token[:12])
        return False


async def _google_access_token(account: dict[str, Any]) -> str:
    global _access_token, _access_token_expires_at
    now = time.time()
    if _access_token and now < _access_token_expires_at:
        return _access_token
    async with _token_lock:
        now = time.time()
        if _access_token and now < _access_token_expires_at:
            return _access_token
        assertion = _service_account_jwt(account)
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                _TOKEN_URL,
                data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": assertion,
                },
            )
        response.raise_for_status()
        payload = response.json()
        token = str(payload.get("access_token") or "").strip()
        if not token:
            raise RuntimeError("FCM OAuth response missing access_token")
        expires_in = int(payload.get("expires_in") or 3600)
        _access_token = token
        _access_token_expires_at = time.time() + max(expires_in - _TOKEN_SKEW_SECONDS, 30)
        return token


def _service_account_jwt(account: dict[str, Any]) -> str:
    now = int(time.time())
    payload = {
        "iss": str(account["client_email"]),
        "scope": _FCM_SCOPE,
        "aud": _TOKEN_URL,
        "iat": now,
        "exp": now + 3600,
    }
    return jwt.encode(payload, str(account["private_key"]), algorithm="RS256")


def _is_dead_token(response: httpx.Response) -> bool:
    try:
        body = response.json()
    except ValueError:
        return False
    error = body.get("error") if isinstance(body, dict) else None
    if not isinstance(error, dict):
        return False
    details = error.get("details")
    if isinstance(details, list):
        for item in details:
            if isinstance(item, dict) and str(item.get("errorCode") or "") in _DEAD_TOKEN_CODES:
                return True
    status = str(error.get("status") or "")
    return status in {"NOT_FOUND", "UNREGISTERED"}
