"""Schemi delle prenotazioni dell'utente autenticato."""

from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from config.constants import BookingStatus, GroupStatus, PartyKind


class BookingGroupItem(BaseModel):
    """Gruppo 1:1 sulla prenotazione. Assente se ``party_kind`` è ``solo``."""

    id: uuid.UUID
    booking_id: uuid.UUID
    host_user_id: uuid.UUID
    share_code: str | None = None
    status: GroupStatus
    title: str | None = None


class PastBookingItem(BaseModel):
    """Prenotazione passata dell'host, con il locale e l'eventuale gruppo."""

    id: uuid.UUID
    venue_id: uuid.UUID
    venue_name: str
    venue_slug: str
    menu_id: uuid.UUID | None = None
    host_user_id: uuid.UUID
    party_kind: PartyKind
    status: BookingStatus
    scheduled_at: datetime
    party_size: int
    note: str | None = None
    group: BookingGroupItem | None = Field(
        default=None,
        description="Presente se la prenotazione è un tavolo di gruppo, anche se chiuso.",
    )


class PastBookingListResponse(BaseModel):
    """Prenotazioni dell'host già svolte o annullate, dalla più recente."""

    bookings: list[PastBookingItem]
