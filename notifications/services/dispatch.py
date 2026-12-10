"""Persistenza inbox + push (fire-and-forget dopo il commit del dominio)."""

from __future__ import annotations

import asyncio
import logging
import uuid
from typing import Any

from config.constants import NotificationType
from config.db.async_session import get_async_sessionmaker
from notifications.services.notify import notify
from notifications.services.push import send_push_to_user

logger = logging.getLogger(__name__)


async def deliver_notification(
    *,
    user_id: uuid.UUID,
    notification_type: NotificationType,
    payload: dict[str, Any],
    dedup_key: str | None = None,
) -> None:
    """Scrive inbox e invia push in una sessione dedicata."""
    factory = get_async_sessionmaker()
    async with factory() as db:
        try:
            await notify(
                db,
                user_id=user_id,
                notification_type=notification_type,
                payload=payload,
                dedup_key=dedup_key,
            )
            await send_push_to_user(
                db,
                user_id=user_id,
                notification_type=notification_type,
                payload=payload,
            )
            await db.commit()
        except Exception:
            await db.rollback()
            logger.exception(
                "notifications.deliver_failed user_id=%s type=%s",
                user_id,
                notification_type.value,
            )


def schedule_notification(
    *,
    user_id: uuid.UUID,
    notification_type: NotificationType,
    payload: dict[str, Any],
    dedup_key: str | None = None,
) -> None:
    """Accoda consegna senza bloccare il service di dominio."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        asyncio.run(
            deliver_notification(
                user_id=user_id,
                notification_type=notification_type,
                payload=payload,
                dedup_key=dedup_key,
            )
        )
        return
    loop.create_task(
        deliver_notification(
            user_id=user_id,
            notification_type=notification_type,
            payload=payload,
            dedup_key=dedup_key,
        )
    )