"""Lettura e scrittura dei ristoranti abituali."""

from __future__ import annotations

import uuid
from decimal import Decimal

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import BookingStatus, VenuePriceBand, VenueStatus
from core.errors.venue_errors import http_error_venue_not_found
from core.models.booking import CoreBooking
from core.models.menu import CoreVenueMenu
from core.models.usual_venue import CoreUsualVenue
from core.models.venue import CoreVenue
from core.schemas.usual_venue import UsualVenueItem, UsualVenueListResponse

_BOOKED = (
    BookingStatus.REQUESTED,
    BookingStatus.CONFIRMED,
    BookingStatus.COMPLETED,
)
_BAND_MARKS = {
    VenuePriceBand.MODEST: "€",
    VenuePriceBand.MODERATE: "€€",
    VenuePriceBand.EXPENSIVE: "€€€",
    VenuePriceBand.VERY_EXPENSIVE: "€€€€",
}


async def list_usual_venues(db: AsyncSession, user: AuthUser) -> UsualVenueListResponse:
    """Preferiti pubblicati, dal più vecchio, più il flag prenotazioni."""
    rows = (
        await db.execute(
            select(CoreUsualVenue, CoreVenue)
            .join(CoreVenue, CoreVenue.id == CoreUsualVenue.venue_id)
            .where(
                CoreUsualVenue.user_id == user.id,
                CoreVenue.status == VenueStatus.PUBLISHED,
            )
            .order_by(CoreUsualVenue.created_at.asc()),
        )
    ).all()
    venues = [pair[1] for pair in rows]
    menus = await _featured_menus(db, [venue.id for venue in venues])
    booked = await _has_bookings(db, user.id)
    return UsualVenueListResponse(
        venues=[_item(venue, menus.get(venue.id)) for venue in venues],
        has_bookings=booked,
    )


async def save_usual_venue(
    db: AsyncSession,
    user: AuthUser,
    venue_id: uuid.UUID,
) -> UsualVenueItem:
    """Aggiunge il locale. Se è già salvato, restituisce la stessa scheda."""
    venue = await db.get(CoreVenue, venue_id)
    if venue is None or venue.status != VenueStatus.PUBLISHED:
        raise http_error_venue_not_found()
    existing = await db.scalar(
        select(CoreUsualVenue.id).where(
            CoreUsualVenue.user_id == user.id,
            CoreUsualVenue.venue_id == venue.id,
        ),
    )
    if existing is None:
        db.add(CoreUsualVenue(user_id=user.id, venue_id=venue.id))
        await db.commit()
    menu = (await _featured_menus(db, [venue.id])).get(venue.id)
    return _item(venue, menu)


async def remove_usual_venue(
    db: AsyncSession,
    user: AuthUser,
    venue_id: uuid.UUID,
) -> None:
    """Toglie il preferito. Se non c'era, non è un errore."""
    await db.execute(
        delete(CoreUsualVenue).where(
            CoreUsualVenue.user_id == user.id,
            CoreUsualVenue.venue_id == venue_id,
        ),
    )
    await db.commit()


async def _has_bookings(db: AsyncSession, user_id: uuid.UUID) -> bool:
    found = await db.scalar(
        select(CoreBooking.id)
        .where(
            CoreBooking.host_user_id == user_id,
            CoreBooking.status.in_(_BOOKED),
        )
        .limit(1),
    )
    return found is not None


async def _featured_menus(
    db: AsyncSession,
    venue_ids: list[uuid.UUID],
) -> dict[uuid.UUID, CoreVenueMenu]:
    """Menu pubblicato con ``sort_order`` più basso, poi il nome."""
    if not venue_ids:
        return {}
    rows = (
        await db.scalars(
            select(CoreVenueMenu)
            .where(
                CoreVenueMenu.venue_id.in_(venue_ids),
                CoreVenueMenu.is_published.is_(True),
            )
            .order_by(CoreVenueMenu.sort_order.asc(), CoreVenueMenu.name.asc()),
        )
    ).all()
    chosen: dict[uuid.UUID, CoreVenueMenu] = {}
    for menu in rows:
        chosen.setdefault(menu.venue_id, menu)
    return chosen


def _item(venue: CoreVenue, menu: CoreVenueMenu | None) -> UsualVenueItem:
    return UsualVenueItem(
        id=venue.id,
        slug=str(venue.slug),
        name=str(venue.name),
        zone_label=_zone_label(venue),
        menu_label=_menu_label(venue, menu),
        price_label=_price_label(venue, menu),
    )


def _zone_label(venue: CoreVenue) -> str:
    parts = [part for part in (venue.neighborhood, venue.city) if part]
    return " · ".join(str(part) for part in parts)


def _menu_label(venue: CoreVenue, menu: CoreVenueMenu | None) -> str:
    if menu is not None:
        if menu.includes:
            return str(menu.includes)
        return str(menu.name)
    if venue.summary:
        return str(venue.summary)
    return ""


def _price_label(venue: CoreVenue, menu: CoreVenueMenu | None) -> str:
    if menu is not None and menu.price_amount is not None:
        return _money(menu.price_amount)
    if venue.price_band is None:
        return ""
    return _BAND_MARKS.get(venue.price_band, "")


def _money(amount: Decimal) -> str:
    if amount == amount.to_integral_value():
        return f"€{int(amount)}"
    return f"€{amount:.2f}"
