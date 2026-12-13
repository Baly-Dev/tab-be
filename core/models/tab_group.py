"""TAB Group persistente: cerchio di TABbers da cui aprire i TAB."""

from __future__ import annotations

import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.sql import func

from config.db import Base


class CoreTabGroup(Base):
    """Template di gruppo. Non è una prenotazione."""

    __tablename__ = "core_tab_groups"
    __table_args__ = (
        UniqueConstraint("share_code", name="uq_core_tab_groups_share_code"),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    host_user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = Column(Text, nullable=False)
    share_code = Column(Text, nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )


class CoreTabGroupMember(Base):
    """TABber nel cerchio, host compreso."""

    __tablename__ = "core_tab_group_members"
    __table_args__ = (
        UniqueConstraint(
            "tab_group_id",
            "user_id",
            name="uq_core_tab_group_members_group_user",
        ),
    )

    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    tab_group_id = Column(
        UUID(as_uuid=True),
        ForeignKey("core_tab_groups.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("auth_users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
