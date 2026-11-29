"""Ristorante abituale: un preferito scelto dalla persona, non una prenotazione."""

from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from config.db import Base


class CoreUsualVenue(Base):
    """Tabella ``core_usual_venues``: locali salvati come abituali."""

    __tablename__ = "core_usual_venues"
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "venue_id",
            name="uq_core_usual_venues_user_venue",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    venue_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core_venues.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
