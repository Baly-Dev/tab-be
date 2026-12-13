"""Catalogo pubblicato dei locali (card explore e dettaglio)."""

from __future__ import annotations

import uuid
from datetime import datetime, time
from decimal import Decimal

from pydantic import BaseModel, Field

from config.constants import VenueCuisineKind, VenueMenuKind, VenuePriceBand, VenueStatus


class VenueCatalogMenuWindowItem(BaseModel):
    """Fascia oraria prenotabile per una carta."""

    weekday: int
    starts_at: time
    ends_at: time


class VenueCatalogMenuImageItem(BaseModel):
    """Immagine di menu."""

    id: uuid.UUID
    url: str
    caption: str | None = None
    sort_order: int = 0


class VenueCatalogMenuItem(BaseModel):
    """Carta pubblicata dal locale."""

    id: uuid.UUID
    name: str
    description: str | None = None
    includes: str | None = None
    price_amount: Decimal | None = None
    compare_at_price: Decimal | None = None
    currency: str = "EUR"
    covers_limit: int | None = None
    offer_starts_at: datetime | None = None
    offer_ends_at: datetime | None = None
    kind: VenueMenuKind
    sort_order: int = 0
    is_published: bool = True
    images: list[VenueCatalogMenuImageItem] = Field(default_factory=list)
    windows: list[VenueCatalogMenuWindowItem] = Field(default_factory=list)


class VenueCatalogImageItem(BaseModel):
    """Foto del locale."""

    id: uuid.UUID
    url: str
    caption: str | None = None
    sort_order: int = 0


class VenueCatalogItem(BaseModel):
    """Riga sintetica per liste e mappe."""

    id: uuid.UUID
    slug: str
    name: str
    neighborhood: str | None = None
    city: str | None = None
    primary_cuisine: str | None = None
    cuisine_kind: VenueCuisineKind | None = None
    price_band: VenuePriceBand | None = None
    cover_url: str | None = None
    status: VenueStatus
    summary: str | None = None
    description: str | None = None
    address_line: str | None = None
    dress_code: str | None = None
    accepts_meal_vouchers: bool = False
    timezone: str = "Europe/Rome"
    latitude: float | None = None
    longitude: float | None = None
    phone: str | None = None
    website: str | None = None
    email: str | None = None
    postal_code: str | None = None
    country: str | None = None
    table_capacity: int = 6
    covers_available: int | None = Field(
        default=None,
        description="Coperti ancora prenotabili sul prossimo pranzo.",
    )
    menus: list[VenueCatalogMenuItem] = Field(default_factory=list)
    images: list[VenueCatalogImageItem] = Field(default_factory=list)


class VenueCatalogListResponse(BaseModel):
    """Locali pubblicati, paginati."""

    items: list[VenueCatalogItem]
    next_cursor: str | None = Field(default=None)
    has_more: bool = Field(default=False)


VenueDetailResponse = VenueCatalogItem
"""Dettaglio locale: stesso payload della card, con galleria e menu completi."""