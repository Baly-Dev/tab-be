from types import SimpleNamespace

from core.utils.communication_prefs import (
    EMAIL_ALERT_TYPES,
    PUSH_ALERT_TYPES,
    allows_product_email,
    allows_push,
    merge_alert_prefs,
    resolve_email_alert_prefs,
    resolve_push_alert_prefs,
)


def test_missing_profile_keeps_channels_on() -> None:
    assert allows_product_email(None, alert_type="connection_request") is True
    assert allows_push(None, alert_type="tab_invite") is True


def test_master_off_disables_every_type() -> None:
    profile = SimpleNamespace(
        email_notifications_enabled=False,
        push_notifications_enabled=False,
        email_alert_prefs={"connection_request": True},
        push_alert_prefs={"tab_invite": True},
    )
    assert allows_product_email(profile, alert_type="connection_request") is False
    assert allows_push(profile, alert_type="tab_invite") is False


def test_per_type_flags_gate_channels() -> None:
    profile = SimpleNamespace(
        email_notifications_enabled=True,
        push_notifications_enabled=True,
        email_alert_prefs={"connection_request": False},
        push_alert_prefs={"tab_invite": False, "booking_confirmed": True},
    )
    assert allows_product_email(profile, alert_type="connection_request") is False
    assert allows_product_email(profile, alert_type="welcome") is True
    assert allows_push(profile, alert_type="tab_invite") is False
    assert allows_push(profile, alert_type="booking_confirmed") is True
    assert allows_push(profile, alert_type="welcome") is True


def test_missing_type_defaults_on() -> None:
    profile = SimpleNamespace(
        email_notifications_enabled=True,
        push_notifications_enabled=True,
        email_alert_prefs={},
        push_alert_prefs={},
    )
    email = resolve_email_alert_prefs(profile)
    push = resolve_push_alert_prefs(profile)
    assert email == {key: True for key in EMAIL_ALERT_TYPES}
    assert push == {key: True for key in PUSH_ALERT_TYPES}


def test_merge_ignores_unknown_keys() -> None:
    merged = merge_alert_prefs(
        {"connection_request": False},
        {"welcome": False},
        EMAIL_ALERT_TYPES,
    )
    assert merged == {"connection_request": False}
    assert "welcome" not in merged
