"""Testi push V1."""

from __future__ import annotations

from config.constants import NotificationType
from notifications.services.copy import render_push_copy


def test_tab_invite_it() -> None:
    title, body = render_push_copy(
        NotificationType.TAB_INVITE,
        {
            "actor_first_name": "Elena",
            "actor_last_name": "Rossi",
            "tab_title": "TAB Isola",
            "scheduled_at": "2026-12-12T12:00:00+00:00",
            "timezone": "Europe/Rome",
        },
        locale="it",
    )
    assert title == "Invito a un TAB"
    assert "Elena Rossi" in body
    assert "TAB Isola" in body
    assert "12 dic · 13:00" in body


def test_booking_confirmed_en() -> None:
    title, body = render_push_copy(
        NotificationType.BOOKING_CONFIRMED,
        {"venue_name": "Ratana"},
        locale="en",
    )
    assert title == "Reservation confirmed"
    assert "Ratana" in body


def test_welcome_it() -> None:
    title, _ = render_push_copy(NotificationType.WELCOME, {}, locale="it")
    assert title == "Benvenuto su TAB"