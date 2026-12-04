"""Catalogo pubblicato dei locali (card explore)."""

from __future__ import annotations

import uuid

from pydantic import BaseModel, Field

from config.constants import VenueCuisineKind, VenuePriceBand
from config.constants import VenueStatus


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


class VenueCatalogListResponse(BaseModel):
    """Locali pubblicati, paginati."""

    items: list[VenueCatalogItem]
    next_cursor: str | None = Field(default=None)
    has_more: bool = Field(default=False)