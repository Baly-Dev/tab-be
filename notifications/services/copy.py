"""Testi push/inbox V1 (semplici, localizzazione minima)."""

from __future__ import annotations

from typing import Any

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
        if lang == "en":
            body = f"{actor} invited you to a TAB"
            if tab_title:
                body = f'{actor} invited you to "{tab_title}"'
            return "TAB invite", body
        body = f"{actor} ti ha invitato a un TAB"
        if tab_title:
            body = f'{actor} ti ha invitato al TAB "{tab_title}"'
        return "Invito a un TAB", body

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