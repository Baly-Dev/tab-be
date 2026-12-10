"""Inbox notifiche."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Header, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from core.utils.cursor_pagination import clamp_limit
from notifications.errors import NotificationNotFoundError, http_error_from_notification
from notifications.schemas.inbox import NotificationItem, NotificationListResponse
from notifications.services.inbox_service import list_inbox, mark_inbox_read

router = APIRouter()


@router.get(
    "/inbox",
    response_model=NotificationListResponse,
    summary="Notifiche in-app",
)
async def get_notification_inbox(
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
    limit: int | None = Query(default=None, ge=1, le=50),
    cursor: str | None = Query(default=None),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
) -> NotificationListResponse:
    page_limit = clamp_limit(limit) if limit is not None else clamp_limit(15)
    return await list_inbox(
        db,
        user_id=user.id,
        limit=page_limit,
        cursor=cursor,
        locale=accept_language,
    )


@router.post(
    "/inbox/{notification_id}/read",
    response_model=NotificationItem,
    summary="Segna notifica come letta",
)
async def post_notification_read(
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
    notification_id: uuid.UUID = Path(),
    accept_language: str | None = Header(default=None, alias="Accept-Language"),
) -> NotificationItem:
    try:
        return await mark_inbox_read(
            db,
            user_id=user.id,
            notification_id=notification_id,
            locale=accept_language,
        )
    except NotificationNotFoundError as exc:
        raise http_error_from_notification(exc) from exc