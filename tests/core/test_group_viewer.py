from core.services.groups_service import classify_group_viewer


def test_member_wins_over_invite_or_share() -> None:
    assert (
        classify_group_viewer(
            is_member=True,
            has_pending_invite=True,
            share_matches=True,
        )
        == "member"
    )


def test_pending_invite_or_share_can_preview() -> None:
    assert (
        classify_group_viewer(
            is_member=False,
            has_pending_invite=True,
            share_matches=False,
        )
        == "invite"
    )
    assert (
        classify_group_viewer(
            is_member=False,
            has_pending_invite=False,
            share_matches=True,
        )
        == "invite"
    )


def test_stranger_cannot_preview() -> None:
    assert (
        classify_group_viewer(
            is_member=False,
            has_pending_invite=False,
            share_matches=False,
        )
        == "none"
    )


def test_public_network_tab_can_preview() -> None:
    assert (
        classify_group_viewer(
            is_member=False,
            has_pending_invite=False,
            share_matches=False,
            public_visible=True,
        )
        == "public"
    )
