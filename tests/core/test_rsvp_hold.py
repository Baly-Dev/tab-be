from datetime import UTC, datetime, timedelta

from core.utils.rsvp_hold import rsvp_deadline_for, venue_cutoff_at


def test_far_booking_gets_a_thirty_minute_hold() -> None:
    now = datetime(2026, 12, 26, 10, 0, tzinfo=UTC)
    lunch = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    assert rsvp_deadline_for(lunch, now) == now + timedelta(minutes=30)


def test_twenty_minutes_out_compresses_to_ten() -> None:
    now = datetime(2026, 12, 26, 11, 40, tzinfo=UTC)
    lunch = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    assert venue_cutoff_at(lunch) == datetime(2026, 12, 26, 11, 50, tzinfo=UTC)
    assert rsvp_deadline_for(lunch, now) == datetime(2026, 12, 26, 11, 50, tzinfo=UTC)


def test_inside_restaurant_cutoff_cannot_book() -> None:
    now = datetime(2026, 12, 26, 11, 52, tzinfo=UTC)
    lunch = datetime(2026, 12, 26, 12, 0, tzinfo=UTC)
    assert rsvp_deadline_for(lunch, now) is None
