"""Schemi dei ristoranti abituali (preferiti dell'utente)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field


class UsualVenueItem(BaseModel):
    """Scheda corta usata dalla striscia sul profilo."""

    id: uuid.UUID
    slug: str
    name: str
    zone_label: str = ""
    menu_label: str = ""
    price_label: str = ""


class UsualVenueListResponse(BaseModel):
    """Preferiti dell'utente e se ha già una prenotazione vera."""

    venues: list[UsualVenueItem]
    has_bookings: bool = Field(
        description="True se esiste una prenotazione requested, confirmed o completed.",
    )


class SaveUsualVenueRequest(BaseModel):
    """Locale da aggiungere ai preferiti."""

    venue_id: uuid.UUID
