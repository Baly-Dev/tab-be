"""Errori HTTP per le prenotazioni host."""

from __future__ import annotations

from fastapi import HTTPException, status


def http_error_booking_window() -> HTTPException:
    """422 quando l'orario non è prenotabile."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.window",
            "message": "The time is outside the menu window",
        },
    )


def http_error_booking_invitees() -> HTTPException:
    """422 quando il gruppo non ha invitati."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.party.invitees",
            "message": "A group table needs at least one invitee",
        },
    )


def http_error_booking_party() -> HTTPException:
    """422 quando il tavolo o il titolo del gruppo non è valido."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.party",
            "message": "Invalid party",
        },
    )


def http_error_booking_capacity() -> HTTPException:
    """422 quando i coperti superano lo slot del locale."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.party.capacity",
            "message": "Too many covers for this slot",
        },
    )


def http_error_booking_not_found() -> HTTPException:
    """404 quando la prenotazione non esiste o non è dell'host."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "booking_not_found",
            "message": "Booking not found",
        },
    )


def http_error_booking_not_cancellable() -> HTTPException:
    """422 quando lo stato non permette l'annullamento."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "booking_not_cancellable",
            "message": "Booking cannot be cancelled",
        },
    )


def http_error_booking_duplicate_slot() -> HTTPException:
    """422 quando l'host ha già un tavolo in quella fascia sullo stesso locale."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.booking.duplicate_slot",
            "message": "You already have a table at this venue in that lunch window",
        },
    )


def http_error_booking_schedule_conflict() -> HTTPException:
    """422 quando l'host ha già un impegno in quella fascia altrove."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.booking.schedule_conflict",
            "message": "You already have lunch booked elsewhere in that window",
        },
    )


def http_error_booking_member_conflict() -> HTTPException:
    """422 quando un invitato ha già un tavolo in quella fascia."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.booking.member_conflict",
            "message": "An invitee already has lunch booked in that window",
        },
    )


def http_error_group_convert_forbidden() -> HTTPException:
    """422 quando la prenotazione non può diventare un TAB."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.group.convert",
            "message": "This booking cannot become a group table",
        },
    )


def http_error_group_full() -> HTTPException:
    """422 quando non restano posti."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.group.full",
            "message": "No seats left on this slot",
        },
    )


def http_error_group_invite_invalid() -> HTTPException:
    """404 quando il codice di invito non esiste."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "catalog.group.invite_invalid",
            "message": "Invite is not valid",
        },
    )


def http_error_group_invite_expired() -> HTTPException:
    """422 quando il TAB o la prenotazione non accettano più adesioni."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.group.invite_expired",
            "message": "Invite has expired",
        },
    )


def http_error_group_already_member() -> HTTPException:
    """422 quando l'utente è già nel gruppo."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.group.already_member",
            "message": "You are already on this TAB",
        },
    )


def http_error_group_leave_forbidden() -> HTTPException:
    """422 quando l'utente non può uscire dal TAB."""
    return HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        detail={
            "code": "catalog.group.leave",
            "message": "You cannot leave this TAB",
        },
    )


def http_error_booking_menu() -> HTTPException:
    """404 quando non c'è un menu pubblicato per il locale."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "menu_not_found",
            "message": "Menu not found",
        },
    )