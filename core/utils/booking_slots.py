"""Fascia pranzo per confrontare prenotazioni."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from core.models.menu import CoreVenueMenuWindow

ROME = ZoneInfo("Europe/Rome")


@dataclass(frozen=True, slots=True)
class LunchSlot:
    """Giorno civile e finestra oraria del menu (minuti da mezzanotte)."""

    on: date
    starts_minute: int
    ends_minute: int


def _minute_of_day(value: time) -> int:
    return value.hour * 60 + value.minute


def _contains(window: CoreVenueMenuWindow, weekday: int, minute: int) -> bool:
    if int(window.weekday) != weekday:
        return False
    start = _minute_of_day(window.starts_at)
    end = _minute_of_day(window.ends_at)
    return start <= minute <= end


def lunch_slot_for(
    scheduled_at: datetime,
    windows: list[CoreVenueMenuWindow],
    *,
    zone: ZoneInfo = ROME,
) -> LunchSlot | None:
    """Risolve la fascia di ``scheduled_at`` sul menu. None se fuori carta."""
    when = scheduled_at.astimezone(zone)
    minute = when.hour * 60 + when.minute
    weekday = when.isoweekday()
    for window in windows:
        if not _contains(window, weekday, minute):
            continue
        return LunchSlot(
            on=when.date(),
            starts_minute=_minute_of_day(window.starts_at),
            ends_minute=_minute_of_day(window.ends_at),
        )
    return None


LUNCH_BAND_START_MINUTE = 12 * 60
LUNCH_BAND_END_MINUTE = 14 * 60 + 30


def _in_zone(value: datetime, zone: ZoneInfo) -> datetime:
    """Datetime aware nella zona. Naive dal wire si legge come UTC."""
    if value.tzinfo is None:
        value = value.replace(tzinfo=UTC)
    return value.astimezone(zone)


def occupies_lunch_band(
    scheduled_at: datetime,
    *,
    zone: ZoneInfo = ROME,
) -> bool:
    """True se l'orario cade nella fascia pranzo TAB (12:00–14:30)."""
    when = _in_zone(scheduled_at, zone)
    minute = when.hour * 60 + when.minute
    return LUNCH_BAND_START_MINUTE <= minute <= LUNCH_BAND_END_MINUTE


def same_lunch_occupancy(
    left: datetime,
    right: datetime,
    *,
    zone: ZoneInfo = ROME,
) -> bool:
    """Stesso giorno civile a Roma, entrambi in fascia pranzo."""
    a = _in_zone(left, zone)
    b = _in_zone(right, zone)
    if a.date() != b.date():
        return False
    return occupies_lunch_band(left, zone=zone) and occupies_lunch_band(
        right,
        zone=zone,
    )


def same_lunch_slot(left: LunchSlot | None, right: LunchSlot | None) -> bool:
    """True se entrambi cadono nella stessa fascia."""
    if left is None or right is None:
        return False
    return left == right


def lunch_slots_overlap(
    left: LunchSlot | None,
    right: LunchSlot | None,
    *,
    when_left: datetime,
    when_right: datetime,
    zone: ZoneInfo = ROME,
) -> bool:
    """Stesso giorno con finestre che si intersecano e orari nell'intersezione."""
    if left is None or right is None:
        return False
    if left.on != right.on:
        return False
    if left == right:
        return True
    start = max(left.starts_minute, right.starts_minute)
    end = min(left.ends_minute, right.ends_minute)
    if start > end:
        return False
    local_left = when_left.astimezone(zone)
    local_right = when_right.astimezone(zone)
    minute_left = local_left.hour * 60 + local_left.minute
    minute_right = local_right.hour * 60 + local_right.minute
    return (
        start <= minute_left <= end
        and start <= minute_right <= end
    )