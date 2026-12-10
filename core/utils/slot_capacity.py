"""Coperti di uno slot: totale del turno meno le prenotazioni attive."""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.constants import MAX_PARTY_SIZE, BookingStatus
from core.models.availability import CoreVenueShift, CoreVenueShiftOverride
from core.models.booking import CoreBooking
from core.utils.booking_slots import ROME, same_lunch_occupancy

ACTIVE = (
    BookingStatus.DRAFT,
    BookingStatus.CONFIRMED,
)

_FALLBACK_COVERS = 8


async def slot_covers_total(
    db: AsyncSession,
    venue_id: uuid.UUID,
    scheduled_at: datetime,
) -> int:
    """Coperti pubblicati per quel pranzo. 0 se il locale è chiuso."""
    when = scheduled_at.astimezone(ROME)
    day = when.date()
    weekday = when.isoweekday()
    override = await db.scalar(
        select(CoreVenueShiftOverride).where(
            CoreVenueShiftOverride.venue_id == venue_id,
            CoreVenueShiftOverride.service_date == day,
        ),
    )
    if override is not None:
        if bool(override.is_closed):
            return 0
        if override.covers_total is not None:
            return int(override.covers_total)
    shift = await db.scalar(
        select(CoreVenueShift)
        .where(
            CoreVenueShift.venue_id == venue_id,
            CoreVenueShift.weekday == weekday,
        )
        .limit(1),
    )
    if shift is not None:
        return int(shift.covers_total)
    return _FALLBACK_COVERS


async def occupied_covers(
    db: AsyncSession,
    venue_id: uuid.UUID,
    scheduled_at: datetime,
) -> int:
    """Somma ``party_size`` delle prenotazioni attive sulla stessa fascia."""
    rows = (
        await db.scalars(
            select(CoreBooking).where(
                CoreBooking.venue_id == venue_id,
                CoreBooking.status.in_(ACTIVE),
            ),
        )
    ).all()
    total = 0
    for booking in rows:
        if same_lunch_occupancy(scheduled_at, booking.scheduled_at):
            total += int(booking.party_size)
    return total


def invite_seat_limits(
    *,
    party_size: int,
    occupied: int = 0,
    covers_total: int = 0,
    grow: bool = False,
    roster_held: int = 0,
) -> tuple[int, int, int]:
    """``(max_party, max_invitees, remaining_extra)``.

    Con dati slot: il tavolo può crescere fino a ``reserved + posti liberi``
    nel turno (tetto ``MAX_PARTY_SIZE``). Senza slot, ``grow`` consente fino a 15
    in conversione tavolo solo → TAB.
    """
    reserved = min(MAX_PARTY_SIZE, max(1, party_size, roster_held))
    if covers_total > 0:
        slot_spare = max(0, int(covers_total) - int(occupied))
        max_party = min(MAX_PARTY_SIZE, reserved + slot_spare)
    elif grow:
        max_party = MAX_PARTY_SIZE
    else:
        max_party = reserved
    max_invitees = max(0, max_party - 1)
    remaining_extra = max(0, max_party - reserved)
    return max_party, max_invitees, remaining_extra
