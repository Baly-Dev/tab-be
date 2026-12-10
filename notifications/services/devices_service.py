"""Registrazione token push per utente autenticato."""

from __future__ import annotations

import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import PushPlatform
from notifications.models.push_device import PushDevice
from notifications.services.copy import normalize_locale


async def upsert_device(
    db: AsyncSession,
    user: AuthUser,
    *,
    token: str,
    platform: PushPlatform,
    locale: str | None,
) -> PushDevice:
    """Associa il token FCM all'utente corrente (idempotente sul token)."""
    normalized = token.strip()
    if not normalized:
        msg = "Device token is required"
        raise ValueError(msg)
    lang = normalize_locale(locale)
    existing = await db.scalar(select(PushDevice).where(PushDevice.token == normalized))
    if existing is not None:
        existing.user_id = user.id
        existing.platform = platform
        existing.locale = lang
        db.add(existing)
        await db.commit()
        await db.refresh(existing)
        return existing

    row = PushDevice(
        user_id=user.id,
        token=normalized,
        platform=platform,
        locale=lang,
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def remove_device(
    db: AsyncSession,
    user: AuthUser,
    *,
    token: str,
) -> None:
    normalized = token.strip()
    if not normalized:
        return
    await db.execute(
        delete(PushDevice).where(
            PushDevice.user_id == user.id,
            PushDevice.token == normalized,
        )
    )
    await db.commit()