from datetime import UTC, date, datetime, time

from core.models.menu import CoreVenueMenuWindow
from core.utils.booking_slots import (
    LunchSlot,
    lunch_slot_for,
    same_lunch_occupancy,
    same_lunch_slot,
)


def _window(
    *,
    weekday: int = 2,
    start: time = time(12, 0),
    end: time = time(14, 30),
) -> CoreVenueMenuWindow:
    row = CoreVenueMenuWindow()
    row.weekday = weekday
    row.starts_at = start
    row.ends_at = end
    return row


def test_lunch_slot_resolves_rome_local_day() -> None:
    windows = [_window(weekday=2)]
    scheduled = datetime(2026, 6, 16, 11, 30, tzinfo=UTC)
    slot = lunch_slot_for(scheduled, windows)
    assert slot == LunchSlot(on=date(2026, 6, 16), starts_minute=12 * 60, ends_minute=14 * 60 + 30)


def test_same_slot_requires_same_window_bounds() -> None:
    left = LunchSlot(on=date(2026, 6, 16), starts_minute=720, ends_minute=870)
    right = LunchSlot(on=date(2026, 6, 16), starts_minute=720, ends_minute=870)
    different_day = LunchSlot(on=date(2026, 6, 17), starts_minute=720, ends_minute=870)
    assert same_lunch_slot(left, right)
    assert not same_lunch_slot(left, different_day)


def test_same_lunch_occupancy_ignores_menu_window_bounds() -> None:
    lunch = datetime(2026, 6, 16, 10, 30, tzinfo=UTC)
    flash = datetime(2026, 6, 16, 10, 45, tzinfo=UTC)
    assert same_lunch_occupancy(lunch, flash)


def test_same_lunch_occupancy_is_per_civil_day() -> None:
    thursday = datetime(2026, 12, 3, 12, 0, tzinfo=UTC)
    friday = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)
    assert same_lunch_occupancy(thursday, thursday)
    assert not same_lunch_occupancy(thursday, friday)