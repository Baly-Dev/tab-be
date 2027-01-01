"""Preferenze di comunicazione sul profilo (email prodotto e push, per tipo)."""

from __future__ import annotations

from typing import Any

from core.models.profile import CoreProfile

EMAIL_ALERT_TYPES: tuple[str, ...] = (
    "connection_request",
)

PUSH_ALERT_TYPES: tuple[str, ...] = (
    "tab_invite",
    "booking_confirmed",
    "booking_cancelled",
    "connection_request",
    "connection_accepted",
)


def expand_alert_prefs(stored: object, keys: tuple[str, ...]) -> dict[str, bool]:
    """Mappa completa: chiave assente = attiva."""
    raw = stored if isinstance(stored, dict) else {}
    return {key: bool(raw.get(key, True)) for key in keys}


def merge_alert_prefs(
    stored: object,
    patch: dict[str, bool],
    keys: tuple[str, ...],
) -> dict[str, bool]:
    """Unisci un PATCH parziale sulle chiavi ammesse."""
    merged = expand_alert_prefs(stored, keys)
    allowed = set(keys)
    for key, value in patch.items():
        if key in allowed:
            merged[key] = bool(value)
    return merged


def resolve_email_alert_prefs(profile: CoreProfile) -> dict[str, bool]:
    prefs = expand_alert_prefs(profile.email_alert_prefs, EMAIL_ALERT_TYPES)
    if not bool(profile.email_notifications_enabled):
        return {key: False for key in EMAIL_ALERT_TYPES}
    return prefs


def resolve_push_alert_prefs(profile: CoreProfile) -> dict[str, bool]:
    prefs = expand_alert_prefs(profile.push_alert_prefs, PUSH_ALERT_TYPES)
    if not bool(profile.push_notifications_enabled):
        return {key: False for key in PUSH_ALERT_TYPES}
    return prefs


def allows_product_email(profile: CoreProfile | None, *, alert_type: str) -> bool:
    """True se si può inviare quell'email di prodotto (non verifica/reset/welcome)."""
    if profile is None or alert_type not in EMAIL_ALERT_TYPES:
        return True
    return bool(resolve_email_alert_prefs(profile).get(alert_type, True))


def allows_push(profile: CoreProfile | None, *, alert_type: str) -> bool:
    """True se si può inviare la push di quel tipo. Welcome e simili restano sempre on."""
    if profile is None or alert_type not in PUSH_ALERT_TYPES:
        return True
    return bool(resolve_push_alert_prefs(profile).get(alert_type, True))


def unknown_alert_keys(patch: dict[str, Any], keys: tuple[str, ...]) -> set[str]:
    return set(patch) - set(keys)
