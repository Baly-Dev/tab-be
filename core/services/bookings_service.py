"""Lettura delle prenotazioni passate dell'host."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import BookingStatus
from core.models.booking import CoreBooking
from core.models.group import CoreGroup
from core.models.venue import CoreVenue
from core.schemas.booking import (
    BookingGroupItem,
    PastBookingItem,
    PastBookingListResponse,
)

PAST_BOOKING_STATUSES = (BookingStatus.COMPLETED, BookingStatus.CANCELLED)


def is_past_host_booking(
    scheduled_at: datetime,
    status: BookingStatus,
    now: datetime,
) -> bool:
    """True se la riga va nello storico: data passata e stato completed o cancelled.

    Lo stato del gruppo non entra nel filtro: un TAB chiuso resta consultabile.
    """
    return scheduled_at < now and status in PAST_BOOKING_STATUSES


async def list_past_host_bookings(
    db: AsyncSession,
    user: AuthUser,
    *,
    now: datetime | None = None,
) -> PastBookingListResponse:
    """Prenotazioni di ``user`` come host, ``scheduled_at`` nel passato, dalla più recente."""
    moment = now if now is not None else datetime.now(UTC)
    rows = (
        await db.execute(
            select(CoreBooking, CoreVenue, CoreGroup)
            .join(CoreVenue, CoreVenue.id == CoreBooking.venue_id)
            .outerjoin(CoreGroup, CoreGroup.booking_id == CoreBooking.id)
            .where(
                CoreBooking.host_user_id == user.id,
                CoreBooking.scheduled_at < moment,
                CoreBooking.status.in_(PAST_BOOKING_STATUSES),
            )
            .order_by(CoreBooking.scheduled_at.desc()),
        )
    ).all()
    items = [_item(booking, venue, group) for booking, venue, group in rows]
    return PastBookingListResponse(bookings=items)


def _item(booking: CoreBooking, venue: CoreVenue, group: CoreGroup | None) -> PastBookingItem:
    return PastBookingItem(
        id=booking.id,
        venue_id=booking.venue_id,
        venue_name=str(venue.name),
        venue_slug=str(venue.slug),
        menu_id=booking.menu_id,
        host_user_id=booking.host_user_id,
        party_kind=booking.party_kind,
        status=booking.status,
        scheduled_at=booking.scheduled_at,
        party_size=int(booking.party_size),
        note=booking.note,
        group=_group_item(group),
    )


def _group_item(group: CoreGroup | None) -> BookingGroupItem | None:
    if group is None:
        return None
    return BookingGroupItem(
        id=group.id,
        booking_id=group.booking_id,
        host_user_id=group.host_user_id,
        share_code=group.share_code,
        status=group.status,
        title=group.title,
    )
