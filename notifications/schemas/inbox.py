"""Inbox in-app paginata."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from config.constants import NotificationType


class NotificationItem(BaseModel):
    """Notifica persistita."""

    id: uuid.UUID
    type: NotificationType
    title: str
    body: str
    created_at: datetime
    read: bool = False
    deep_link: str | None = None


class NotificationListResponse(BaseModel):
    """Blocco di notifiche dal più recente."""

    items: list[NotificationItem]
    next_cursor: str | None = Field(default=None)
    has_more: bool = Field(default=False)