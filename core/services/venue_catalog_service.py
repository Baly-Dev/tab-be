"""Lettura paginata del catalogo pubblicato."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.constants import VenueStatus
from core.models.venue import CoreVenue
from core.schemas.venue_catalog import VenueCatalogItem, VenueCatalogListResponse
from core.utils.cursor_pagination import paginate_slice


def _venue_sort_key(item: VenueCatalogItem) -> tuple:
    return (item.name.casefold(), item.id)


async def list_published_venues(
    db: AsyncSession,
    *,
    limit: int | None = None,
    cursor: str | None = None,
) -> VenueCatalogListResponse:
    """Locali ``published`` in ordine alfabetico."""
    rows = list(
        (
            await db.scalars(
                select(CoreVenue)
                .where(CoreVenue.status == VenueStatus.PUBLISHED)
                .order_by(CoreVenue.name.asc(), CoreVenue.id.asc()),
            )
        ).all(),
    )
    items = [
        VenueCatalogItem(
            id=row.id,
            slug=row.slug,
            name=row.name,
            neighborhood=row.neighborhood,
            city=row.city,
            primary_cuisine=row.primary_cuisine,
            cuisine_kind=row.cuisine_kind,
            price_band=row.price_band,
            cover_url=row.cover_url,
            status=row.status,
        )
        for row in rows
    ]
    page, next_cursor, has_more = paginate_slice(
        items,
        limit=limit,
        cursor=cursor,
        key=_venue_sort_key,
        descending=False,
    )
    return VenueCatalogListResponse(
        items=page,
        next_cursor=next_cursor,
        has_more=has_more,
    )