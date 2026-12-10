"""Token FCM/APNs registrati per utente."""

from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, Enum, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from config.constants import PushPlatform
from config.db import Base


class PushDevice(Base):
    """Un device mobile che può ricevere push via FCM."""

    __tablename__ = "push_devices"
    __table_args__ = (UniqueConstraint("token", name="uq_push_devices_token"),)

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    token = Column(Text, nullable=False)
    platform = Column(
        Enum(
            PushPlatform,
            name="push_platform",
            values_callable=lambda obj: [m.value for m in obj],
        ),
        nullable=False,
    )
    locale = Column(Text, nullable=False, server_default="it")
    created_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )