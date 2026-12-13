"""Costruzione payload notifica (contratto JSONB condiviso web/native)."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from core.models.profile import CoreProfile
from services.storage import public_asset_url


async def snapshot_actor(db: AsyncSession, user_id: uuid.UUID) -> dict[str, Any]:
    """Dati attore al momento dell'evento."""
    user = await db.get(AuthUser, user_id)
    profile = await db.get(CoreProfile, user_id)
    first_name = (
        str(profile.first_name).strip() if profile is not None and profile.first_name else None
    )
    last_name = (
        str(profile.last_name).strip() if profile is not None and profile.last_name else None
    )
    avatar = public_asset_url(profile.avatar_url) if profile is not None else None
    return {
        "actor_id": str(user_id),
        "actor_username": str(user.username) if user is not None else None,
        "actor_first_name": first_name or None,
        "actor_last_name": last_name or None,
        "actor_avatar_url": str(avatar).strip() if avatar else None,
    }


def connection_payload(
    *,
    connection_id: uuid.UUID,
    actor: dict[str, Any],
    deep_link: str,
) -> dict[str, Any]:
    return {
        **actor,
        "entity_type": "connection",
        "entity_id": str(connection_id),
        "deep_link": deep_link,
    }


def tab_invite_payload(
    *,
    invite_id: uuid.UUID,
    group_id: uuid.UUID,
    actor: dict[str, Any],
    tab_title: str | None,
    venue_name: str | None,
    deep_link: str,
    share_code: str | None = None,
    scheduled_at: datetime | None = None,
    timezone: str | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        **actor,
        "entity_type": "tab_invite",
        "entity_id": str(invite_id),
        "group_id": str(group_id),
        "tab_title": tab_title,
        "venue_name": venue_name,
        "deep_link": deep_link,
    }
    code = (share_code or "").strip()
    if code:
        payload["share_code"] = code
    if scheduled_at is not None:
        payload["scheduled_at"] = scheduled_at.isoformat()
    zone = (timezone or "").strip()
    if zone:
        payload["timezone"] = zone
    return payload


def booking_payload(
    *,
    booking_id: uuid.UUID,
    venue_name: str | None,
    deep_link: str,
) -> dict[str, Any]:
    return {
        "entity_type": "booking",
        "entity_id": str(booking_id),
        "venue_name": venue_name,
        "deep_link": deep_link,
    }