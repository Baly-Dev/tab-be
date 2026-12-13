"""Coperti di uno slot: totale del turno meno le prenotazioni attive."""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.constants import MAX_PARTY_SIZE, BookingStatus
from core.models.availability import CoreVenueShift, CoreVenueShiftOverride
from core.models.booking import CoreBooking
from core.utils.booking_slots import (
    LUNCH_BAND_END_MINUTE,
    ROME,
    occupies_lunch_band,
    same_lunch_occupancy,
)

ACTIVE = (
    BookingStatus.DRAFT,
    BookingStatus.CONFIRMED,
)

_FALLBACK_COVERS = 8
_COVERS_LOOKAHEAD_DAYS = 7


def lunch_search_start(now: datetime | None = None) -> date:
    """Primo giorno in cui si può ancora prenotare il pranzo (Roma)."""
    when = (now or datetime.now(ROME)).astimezone(ROME)
    minute = when.hour * 60 + when.minute
    if minute > LUNCH_BAND_END_MINUTE:
        return (when + timedelta(days=1)).date()
    return when.date()


def remaining_covers_for_window(
    *,
    start_on: date,
    weekday_covers: dict[int, int],
    overrides: dict[date, tuple[bool, int | None]],
    occupied_by_date: dict[date, int],
    days: int = _COVERS_LOOKAHEAD_DAYS,
) -> int | None:
    """Primo turno aperto da ``start_on``: totale meno occupati. None se chiuso."""
    for offset in range(days):
        day = start_on + timedelta(days=offset)
        weekday = day.isoweekday()
        closed, override_total = overrides.get(day, (False, None))
        if closed:
            continue
        total = override_total if override_total is not None else weekday_covers.get(weekday)
        if total is None:
            continue
        occupied = occupied_by_date.get(day, 0)
        return max(0, int(total) - int(occupied))
    return None


async def remaining_covers_by_venue(
    db: AsyncSession,
    venue_ids: list[uuid.UUID],
    *,
    now: datetime | None = None,
) -> dict[uuid.UUID, int]:
    """Coperti ancora prenotabili sul prossimo pranzo, per locale."""
    if not venue_ids:
        return {}
    start_on = lunch_search_start(now)
    end_on = start_on + timedelta(days=_COVERS_LOOKAHEAD_DAYS - 1)
    weekday_covers: dict[uuid.UUID, dict[int, int]] = defaultdict(dict)
    for shift in (
        await db.scalars(
            select(CoreVenueShift).where(CoreVenueShift.venue_id.in_(venue_ids)),
        )
    ).all():
        weekday = int(shift.weekday)
        covers = int(shift.covers_total)
        current = weekday_covers[shift.venue_id].get(weekday)
        if current is None or covers > current:
            weekday_covers[shift.venue_id][weekday] = covers
    overrides_by_venue: dict[uuid.UUID, dict[date, tuple[bool, int | None]]] = defaultdict(dict)
    for override in (
        await db.scalars(
            select(CoreVenueShiftOverride).where(
                CoreVenueShiftOverride.venue_id.in_(venue_ids),
                CoreVenueShiftOverride.service_date >= start_on,
                CoreVenueShiftOverride.service_date <= end_on,
            ),
        )
    ).all():
        overrides_by_venue[override.venue_id][override.service_date] = (
            bool(override.is_closed),
            int(override.covers_total) if override.covers_total is not None else None,
        )
    occupied: dict[uuid.UUID, dict[date, int]] = defaultdict(lambda: defaultdict(int))
    for booking in (
        await db.scalars(
            select(CoreBooking).where(
                CoreBooking.venue_id.in_(venue_ids),
                CoreBooking.status.in_(ACTIVE),
            ),
        )
    ).all():
        scheduled_at = booking.scheduled_at
        if not occupies_lunch_band(scheduled_at):
            continue
        if scheduled_at.tzinfo is None:
            scheduled_at = scheduled_at.replace(tzinfo=UTC)
        day = scheduled_at.astimezone(ROME).date()
        occupied[booking.venue_id][day] += int(booking.party_size)
    available: dict[uuid.UUID, int] = {}
    for venue_id in venue_ids:
        remaining = remaining_covers_for_window(
            start_on=start_on,
            weekday_covers=weekday_covers.get(venue_id, {}),
            overrides=overrides_by_venue.get(venue_id, {}),
            occupied_by_date=occupied.get(venue_id, {}),
        )
        if remaining is not None:
            available[venue_id] = remaining
    return available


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
