"""Vincoli di sovrapposizione per host, membri e invitati."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.constants import BookingStatus
from core.models.booking import CoreBooking
from core.models.group import CoreGroup, CoreGroupMember
from core.models.menu import CoreVenueMenuWindow
from core.utils.booking_slots import same_lunch_occupancy

ACTIVE_BOOKING_STATUSES = (
    BookingStatus.DRAFT,
    BookingStatus.REQUESTED,
    BookingStatus.CONFIRMED,
)


async def load_menu_windows(
    db: AsyncSession,
    menu_id: uuid.UUID,
) -> list[CoreVenueMenuWindow]:
    rows = await db.scalars(
        select(CoreVenueMenuWindow).where(CoreVenueMenuWindow.menu_id == menu_id),
    )
    return list(rows.all())


async def load_user_commitments(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    after: datetime,
) -> list[CoreBooking]:
    """Prenotazioni future attive come host o come membro di gruppo."""
    host_ids = (
        await db.scalars(
            select(CoreBooking.id).where(
                CoreBooking.host_user_id == user_id,
                CoreBooking.status.in_(ACTIVE_BOOKING_STATUSES),
                CoreBooking.scheduled_at > after,
            ),
        )
    ).all()
    member_ids = (
        await db.scalars(
            select(CoreBooking.id)
            .join(CoreGroup, CoreGroup.booking_id == CoreBooking.id)
            .join(CoreGroupMember, CoreGroupMember.group_id == CoreGroup.id)
            .where(
                CoreGroupMember.user_id == user_id,
                CoreBooking.status.in_(ACTIVE_BOOKING_STATUSES),
                CoreBooking.scheduled_at > after,
            ),
        )
    ).all()
    seen: set[uuid.UUID] = set()
    ordered: list[uuid.UUID] = []
    for booking_id in [*host_ids, *member_ids]:
        if booking_id in seen:
            continue
        seen.add(booking_id)
        ordered.append(booking_id)
    if not ordered:
        return []
    rows = await db.scalars(select(CoreBooking).where(CoreBooking.id.in_(ordered)))
    return list(rows.all())


async def assert_booking_allowed(
    db: AsyncSession,
    user_id: uuid.UUID,
    *,
    venue_id: uuid.UUID,
    menu_id: uuid.UUID,
    scheduled_at: datetime,
    now: datetime,
) -> None:
    """Solleva HTTPException se l'host viola i vincoli di fascia o sede."""
    from core.errors.booking_errors import (
        http_error_booking_duplicate_slot,
        http_error_booking_schedule_conflict,
    )

    moment = now if now.tzinfo is not None else now.replace(tzinfo=UTC)
    commitments = await load_user_commitments(db, user_id, after=moment)
    for existing in commitments:
        if not same_lunch_occupancy(scheduled_at, existing.scheduled_at):
            continue
        if existing.venue_id == venue_id:
            raise http_error_booking_duplicate_slot()
        raise http_error_booking_schedule_conflict()


async def assert_invitees_allowed(
    db: AsyncSession,
    invitee_ids: list[uuid.UUID],
    *,
    menu_id: uuid.UUID,
    scheduled_at: datetime,
    now: datetime,
) -> None:
    """Ogni invitato deve essere libero in quella fascia."""
    from core.errors.booking_errors import http_error_booking_member_conflict

    moment = now if now.tzinfo is not None else now.replace(tzinfo=UTC)
    for invitee_id in invitee_ids:
        commitments = await load_user_commitments(db, invitee_id, after=moment)
        for existing in commitments:
            if same_lunch_occupancy(scheduled_at, existing.scheduled_at):
                raise http_error_booking_member_conflict()