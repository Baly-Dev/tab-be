"""Lettura inbox in-app paginata."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.utils.cursor_pagination import clamp_limit, paginate_slice
from notifications.models.notification import Notification
from notifications.errors import NotificationNotFoundError
from notifications.schemas.inbox import NotificationItem, NotificationListResponse
from notifications.services.copy import render_push_copy


def _item_key(item: NotificationItem) -> tuple:
    return (item.created_at, item.id)


async def list_inbox(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    limit: int | None,
    cursor: str | None,
    locale: str | None = None,
) -> NotificationListResponse:
    rows = list(
        (
            await db.scalars(
                select(Notification)
                .where(Notification.user_id == user_id)
                .order_by(Notification.created_at.desc(), Notification.id.desc())
            )
        ).all()
    )
    items = [_to_item(row, locale=locale) for row in rows]
    page_limit = clamp_limit(limit)
    page, next_cursor, has_more = paginate_slice(
        items,
        limit=page_limit,
        cursor=cursor,
        key=_item_key,
        descending=True,
    )
    return NotificationListResponse(items=page, next_cursor=next_cursor, has_more=has_more)


async def mark_inbox_read(
    db: AsyncSession,
    *,
    user_id: uuid.UUID,
    notification_id: uuid.UUID,
    locale: str | None = None,
) -> NotificationItem:
    """Segna una notifica come letta per il destinatario."""
    row = await db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
    )
    if row is None:
        raise NotificationNotFoundError
    if not row.read:
        row.read = True
        row.read_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(row)
    return _to_item(row, locale=locale)


def _to_item(row: Notification, *, locale: str | None) -> NotificationItem:
    payload = row.payload if isinstance(row.payload, dict) else {}
    title, body = render_push_copy(row.type, payload, locale=locale)
    raw_link = payload.get("deep_link")
    deep_link = str(raw_link).strip() if raw_link else ""
    return NotificationItem(
        id=row.id,
        type=row.type,
        title=title,
        body=body,
        created_at=row.created_at,
        read=bool(row.read),
        deep_link=deep_link or None,
    )