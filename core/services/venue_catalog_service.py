"""Lettura paginata del catalogo pubblicato."""

from __future__ import annotations

import uuid
from collections import defaultdict
from decimal import Decimal

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config.constants import VenueStatus
from core.models.availability import CoreVenueShift
from core.models.menu import CoreVenueMenu, CoreVenueMenuImage, CoreVenueMenuWindow
from core.models.venue import CoreVenue, CoreVenueImage
from core.schemas.venue_catalog import (
    VenueCatalogImageItem,
    VenueCatalogItem,
    VenueCatalogListResponse,
    VenueCatalogMenuImageItem,
    VenueCatalogMenuItem,
    VenueCatalogMenuWindowItem,
)
from core.utils.cursor_pagination import paginate_slice
from core.utils.slot_capacity import remaining_covers_by_venue

_DEFAULT_TABLE_CAPACITY = 6


def _venue_sort_key(item: VenueCatalogItem) -> tuple:
    return (item.name.casefold(), item.id)


def _float_coord(value: Decimal | None) -> float | None:
    if value is None:
        return None
    return float(value)


async def _published_menus(
    db: AsyncSession,
    venue_ids: list[uuid.UUID],
    *,
    include_windows: bool,
    include_menu_images: bool,
) -> dict[uuid.UUID, list[VenueCatalogMenuItem]]:
    if not venue_ids:
        return {}
    rows = list(
        (
            await db.scalars(
                select(CoreVenueMenu)
                .where(
                    CoreVenueMenu.venue_id.in_(venue_ids),
                    CoreVenueMenu.is_published.is_(True),
                )
                .order_by(CoreVenueMenu.sort_order.asc(), CoreVenueMenu.name.asc()),
            )
        ).all(),
    )
    menu_ids = [row.id for row in rows]
    windows_by_menu: dict[uuid.UUID, list[VenueCatalogMenuWindowItem]] = defaultdict(list)
    images_by_menu: dict[uuid.UUID, list[VenueCatalogMenuImageItem]] = defaultdict(list)
    if include_windows and menu_ids:
        for window in (
            await db.scalars(
                select(CoreVenueMenuWindow)
                .where(CoreVenueMenuWindow.menu_id.in_(menu_ids))
                .order_by(CoreVenueMenuWindow.weekday.asc(), CoreVenueMenuWindow.starts_at.asc()),
            )
        ).all():
            windows_by_menu[window.menu_id].append(
                VenueCatalogMenuWindowItem(
                    weekday=int(window.weekday),
                    starts_at=window.starts_at,
                    ends_at=window.ends_at,
                )
            )
    if include_menu_images and menu_ids:
        for image in (
            await db.scalars(
                select(CoreVenueMenuImage)
                .where(CoreVenueMenuImage.menu_id.in_(menu_ids))
                .order_by(CoreVenueMenuImage.sort_order.asc()),
            )
        ).all():
            images_by_menu[image.menu_id].append(
                VenueCatalogMenuImageItem(
                    id=image.id,
                    url=image.url,
                    caption=image.caption,
                    sort_order=int(image.sort_order),
                )
            )
    by_venue: dict[uuid.UUID, list[VenueCatalogMenuItem]] = defaultdict(list)
    for row in rows:
        by_venue[row.venue_id].append(
            VenueCatalogMenuItem(
                id=row.id,
                name=row.name,
                description=row.description,
                includes=row.includes,
                price_amount=row.price_amount,
                compare_at_price=row.compare_at_price,
                currency=row.currency,
                covers_limit=row.covers_limit,
                offer_starts_at=row.offer_starts_at,
                offer_ends_at=row.offer_ends_at,
                kind=row.kind,
                sort_order=int(row.sort_order),
                is_published=bool(row.is_published),
                images=images_by_menu.get(row.id, []),
                windows=windows_by_menu.get(row.id, []),
            )
        )
    return by_venue


async def _venue_images(
    db: AsyncSession,
    venue_ids: list[uuid.UUID],
) -> dict[uuid.UUID, list[VenueCatalogImageItem]]:
    if not venue_ids:
        return {}
    by_venue: dict[uuid.UUID, list[VenueCatalogImageItem]] = defaultdict(list)
    for image in (
        await db.scalars(
            select(CoreVenueImage)
            .where(CoreVenueImage.venue_id.in_(venue_ids))
            .order_by(CoreVenueImage.sort_order.asc()),
        )
    ).all():
        by_venue[image.venue_id].append(
            VenueCatalogImageItem(
                id=image.id,
                url=image.url,
                caption=image.caption,
                sort_order=int(image.sort_order),
            )
        )
    return by_venue


async def _table_capacity(db: AsyncSession, venue_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
    if not venue_ids:
        return {}
    capacities: dict[uuid.UUID, int] = {}
    for shift in (
        await db.scalars(
            select(CoreVenueShift)
            .where(CoreVenueShift.venue_id.in_(venue_ids))
            .order_by(CoreVenueShift.covers_total.desc()),
        )
    ).all():
        venue_id = shift.venue_id
        if venue_id in capacities:
            continue
        capacities[venue_id] = max(_DEFAULT_TABLE_CAPACITY, int(shift.covers_total))
    return capacities


def _item_from_row(
    row: CoreVenue,
    *,
    menus: list[VenueCatalogMenuItem],
    images: list[VenueCatalogImageItem],
    table_capacity: int,
    covers_available: int | None = None,
) -> VenueCatalogItem:
    return VenueCatalogItem(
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
        summary=row.summary,
        description=row.description,
        address_line=row.address_line,
        dress_code=row.dress_code,
        accepts_meal_vouchers=bool(row.accepts_meal_vouchers),
        timezone=row.timezone or "Europe/Rome",
        latitude=_float_coord(row.latitude),
        longitude=_float_coord(row.longitude),
        phone=row.phone,
        website=row.website,
        email=row.email,
        postal_code=row.postal_code,
        country=row.country,
        table_capacity=table_capacity,
        covers_available=covers_available,
        menus=menus,
        images=images,
    )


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
    venue_ids = [row.id for row in rows]
    menus_by_venue = await _published_menus(
        db,
        venue_ids,
        include_windows=True,
        include_menu_images=False,
    )
    items = [
        _item_from_row(
            row,
            menus=menus_by_venue.get(row.id, []),
            images=[],
            table_capacity=_DEFAULT_TABLE_CAPACITY,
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
    page_ids = [item.id for item in page]
    capacities = await _table_capacity(db, page_ids)
    available = await remaining_covers_by_venue(db, page_ids)
    page = [
        item.model_copy(
            update={
                "table_capacity": capacities.get(item.id, _DEFAULT_TABLE_CAPACITY),
                "covers_available": available.get(item.id),
            }
        )
        for item in page
    ]
    return VenueCatalogListResponse(
        items=page,
        next_cursor=next_cursor,
        has_more=has_more,
    )


async def get_published_venue_by_slug(db: AsyncSession, slug: str) -> VenueCatalogItem:
    """Dettaglio di un locale pubblicato."""
    row = await db.scalar(
        select(CoreVenue).where(
            CoreVenue.slug == slug,
            CoreVenue.status == VenueStatus.PUBLISHED,
        )
    )
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "venue_not_found", "message": "Venue not found"},
        )
    menus_by_venue = await _published_menus(
        db,
        [row.id],
        include_windows=True,
        include_menu_images=True,
    )
    images_by_venue = await _venue_images(db, [row.id])
    capacities = await _table_capacity(db, [row.id])
    available = await remaining_covers_by_venue(db, [row.id])
    return _item_from_row(
        row,
        menus=menus_by_venue.get(row.id, []),
        images=images_by_venue.get(row.id, []),
        table_capacity=capacities.get(row.id, _DEFAULT_TABLE_CAPACITY),
        covers_available=available.get(row.id),
    )