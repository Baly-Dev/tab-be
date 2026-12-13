"""Testi push/inbox V1 (semplici, localizzazione minima)."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from config.constants import NotificationType

_LOCALE_IT = "it"


def normalize_locale(locale: str | None) -> str:
    raw = (locale or _LOCALE_IT).strip().lower()
    if raw.startswith("en"):
        return "en"
    return "it"


def _actor_label(payload: dict[str, Any]) -> str:
    first = str(payload.get("actor_first_name") or "").strip()
    last = str(payload.get("actor_last_name") or "").strip()
    full = f"{first} {last}".strip()
    if full:
        return full
    username = str(payload.get("actor_username") or "").strip()
    if username:
        return username
    return "Qualcuno" if normalize_locale(None) == "it" else "Someone"


def _venue_label(payload: dict[str, Any]) -> str:
    name = str(payload.get("venue_name") or "").strip()
    return name or "il locale"


_IT_MONTHS = (
    "gen",
    "feb",
    "mar",
    "apr",
    "mag",
    "giu",
    "lug",
    "ago",
    "set",
    "ott",
    "nov",
    "dic",
)
_EN_MONTHS = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _slot_label(payload: dict[str, Any], lang: str) -> str | None:
    """Data e ora del pranzo, nel fuso del locale. Es. ``12 dic · 13:00``."""
    raw = str(payload.get("scheduled_at") or "").strip()
    if not raw:
        return None
    try:
        moment = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    zone_name = str(payload.get("timezone") or "Europe/Rome").strip() or "Europe/Rome"
    try:
        zone = ZoneInfo(zone_name)
    except ZoneInfoNotFoundError:
        zone = ZoneInfo("Europe/Rome")
    local = moment.astimezone(zone)
    months = _EN_MONTHS if lang == "en" else _IT_MONTHS
    clock = local.strftime("%H:%M")
    return f"{local.day} {months[local.month - 1]} · {clock}"


def _with_slot(body: str, slot: str | None) -> str:
    if not slot:
        return body
    return f"{body} · {slot}"


def render_push_copy(
    notification_type: NotificationType,
    payload: dict[str, Any],
    *,
    locale: str | None = None,
) -> tuple[str, str]:
    """Restituisce (title, body) per push e inbox."""
    lang = normalize_locale(locale)
    actor = _actor_label(payload)
    venue = _venue_label(payload)
    tab_title = str(payload.get("tab_title") or "").strip()

    if notification_type == NotificationType.TAB_INVITE:
        slot = _slot_label(payload, lang)
        if lang == "en":
            body = f"{actor} invited you to a TAB"
            if tab_title:
                body = f'{actor} invited you to "{tab_title}"'
            return "TAB invite", _with_slot(body, slot)
        body = f"{actor} ti ha invitato a un TAB"
        if tab_title:
            body = f'{actor} ti ha invitato al TAB "{tab_title}"'
        return "Invito a un TAB", _with_slot(body, slot)

    if notification_type == NotificationType.BOOKING_CONFIRMED:
        if lang == "en":
            return (
                "Reservation confirmed",
                f"Your table at {venue} is booked.",
            )
        return (
            "Prenotazione confermata",
            f"Il tavolo da {venue} è prenotato.",
        )

    if notification_type == NotificationType.BOOKING_CANCELLED:
        if lang == "en":
            return (
                "Reservation cancelled",
                f"Your reservation at {venue} was cancelled.",
            )
        return (
            "Prenotazione annullata",
            f"La prenotazione da {venue} è stata annullata.",
        )

    if notification_type == NotificationType.WELCOME:
        if lang == "en":
            return (
                "Welcome to TAB",
                "Your profile is ready. Explore venues near you.",
            )
        return (
            "Benvenuto su TAB",
            "Il tuo profilo è pronto. Scopri i locali intorno a te.",
        )

    if notification_type == NotificationType.CONNECTION_REQUEST:
        if lang == "en":
            return ("New follow request", f"{actor} wants to follow you.")
        return ("Richiesta di follow", f"{actor} vuole seguirti.")

    if notification_type == NotificationType.CONNECTION_ACCEPTED:
        if lang == "en":
            return ("Follow request accepted", f"{actor} accepted your request.")
        return ("Richiesta accettata", f"{actor} ha accettato la tua richiesta.")

    if lang == "en":
        return ("TAB", "You have a new update on TAB.")
    return ("TAB", "Hai un nuovo aggiornamento su TAB.")