from core.utils.slot_capacity import invite_seat_limits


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
