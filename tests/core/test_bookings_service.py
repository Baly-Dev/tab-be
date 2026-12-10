from datetime import UTC, datetime, timedelta

from config.constants import BookingStatus, GroupStatus
from core.services.bookings_service import PAST_BOOKING_STATUSES, is_past_host_booking


def test_completed_and_cancelled_in_the_past_are_listed() -> None:
    now = datetime(2026, 11, 29, 15, 0, tzinfo=UTC)
    then = now - timedelta(days=3)
    assert is_past_host_booking(then, BookingStatus.COMPLETED, now)
    assert is_past_host_booking(then, BookingStatus.CANCELLED, now)
    assert is_past_host_booking(then, BookingStatus.NO_SHOW, now)


def test_open_or_future_bookings_stay_off_the_history() -> None:
    now = datetime(2026, 11, 29, 15, 0, tzinfo=UTC)
    past = now - timedelta(hours=1)
    future = now + timedelta(hours=1)
    assert not is_past_host_booking(past, BookingStatus.DRAFT, now)
    assert not is_past_host_booking(past, BookingStatus.CONFIRMED, now)
    assert not is_past_host_booking(future, BookingStatus.COMPLETED, now)


def test_group_status_is_not_a_booking_filter() -> None:
    assert BookingStatus.COMPLETED in PAST_BOOKING_STATUSES
    assert GroupStatus.CLOSED not in PAST_BOOKING_STATUSES
