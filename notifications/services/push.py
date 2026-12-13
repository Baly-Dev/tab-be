"""Invio push FCM (legacy HTTP)."""

from __future__ import annotations

import logging
import uuid
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import get_settings
from config.constants import NotificationType
from notifications.models.push_device import PushDevice
from notifications.services.copy import render_push_copy

logger = logging.getLogger(__name__)
_FCM_URL = "https://fcm.googleapis.com/fcm/send"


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
    devices = await list_tokens_for_user(db, user_id)
    if not devices:
        return
    for device in devices:
        title, body = render_push_copy(
            notification_type,
            payload,
            locale=device.locale,
        )
        await _send_fcm(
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


async def _send_fcm(
    *,
    token: str,
    title: str,
    body: str,
    data: dict[str, str],
) -> None:
    server_key = get_settings().fcm_server_key.strip()
    if not server_key:
        logger.info("push.skip fcm_unconfigured title=%s", title)
        return
    headers = {
        "Authorization": f"key={server_key}",
        "Content-Type": "application/json",
    }
    message = {
        "to": token,
        "notification": {"title": title, "body": body, "sound": "default"},
        "data": data,
        "priority": "high",
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(_FCM_URL, headers=headers, json=message)
        if response.status_code >= 400:
            logger.warning(
                "push.fcm_failed status=%s body=%s token_prefix=%s",
                response.status_code,
                response.text[:200],
                token[:12],
            )
    except Exception:
        logger.exception("push.fcm_error token_prefix=%s", token[:12])