from datetime import date, datetime

from core.utils.booking_slots import LUNCH_BAND_END_MINUTE, ROME
from core.utils.slot_capacity import (
    invite_seat_limits,
    lunch_search_start,
    remaining_covers_for_window,
)


def test_reserved_party_caps_invites() -> None:
    max_party, max_invitees, remaining_extra = invite_seat_limits(party_size=6)
    assert max_party == 6
    assert max_invitees == 5
    assert remaining_extra == 0


def test_convert_can_grow_to_fifteen() -> None:
    max_party, max_invitees, remaining_extra = invite_seat_limits(
        party_size=1,
        grow=True,
    )
    assert max_party == 15
    assert max_invitees == 14
    assert remaining_extra == 14


def test_party_size_never_exceeds_fifteen() -> None:
    max_party, max_invitees, remaining_extra = invite_seat_limits(party_size=20)
    assert max_party == 15
    assert max_invitees == 14
    assert remaining_extra == 0


def test_slot_spare_grows_reserved_party() -> None:
    max_party, max_invitees, remaining_extra = invite_seat_limits(
        party_size=2,
        occupied=6,
        covers_total=12,
    )
    assert max_party == 8
    assert max_invitees == 7
    assert remaining_extra == 6


def test_slot_full_blocks_growth() -> None:
    max_party, _max_invitees, remaining_extra = invite_seat_limits(
        party_size=3,
        occupied=10,
        covers_total=10,
    )
    assert max_party == 3
    assert remaining_extra == 0


def test_roster_held_above_party_size_counts_slot_spare() -> None:
    max_party, _max_invitees, remaining_extra = invite_seat_limits(
        party_size=2,
        roster_held=4,
        occupied=4,
        covers_total=12,
    )
    assert max_party == 12
    assert remaining_extra == 8


def test_lunch_search_start_rolls_after_band() -> None:
    before = datetime(2026, 12, 14, 14, 30, tzinfo=ROME)
    after = datetime(2026, 12, 14, 14, 31, tzinfo=ROME)
    assert lunch_search_start(before) == date(2026, 12, 14)
    assert lunch_search_start(after) == date(2026, 12, 15)
    assert LUNCH_BAND_END_MINUTE == 14 * 60 + 30


def test_remaining_covers_skips_closed_day() -> None:
    monday = date(2026, 12, 14)
    remaining = remaining_covers_for_window(
        start_on=monday,
        weekday_covers={1: 24, 2: 24},
        overrides={monday: (True, None)},
        occupied_by_date={date(2026, 12, 15): 6},
    )
    assert remaining == 18


def test_remaining_covers_none_when_no_shift() -> None:
    remaining = remaining_covers_for_window(
        start_on=date(2026, 12, 14),
        weekday_covers={},
        overrides={},
        occupied_by_date={},
    )
    assert remaining is None
