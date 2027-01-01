"""Lettura e creazione delle prenotazioni host."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import (
    MAX_PARTY_SIZE,
    MIN_GROUP_PARTY_SIZE,
    BookingStatus,
    GroupInviteStatus,
    GroupMemberRole,
    GroupStatus,
    GroupVisibility,
    PartyKind,
    VenueStatus,
)
from core.errors.booking_errors import (
    http_error_booking_capacity,
    http_error_booking_cutoff,
    http_error_booking_menu,
    http_error_booking_not_cancellable,
    http_error_booking_not_found,
    http_error_booking_party,
    http_error_booking_rebind,
    http_error_booking_window,
)
from core.errors.venue_errors import http_error_venue_not_found
from core.models.booking import CoreBooking
from core.models.group import CoreGroup, CoreGroupInvite, CoreGroupMember
from core.models.menu import CoreVenueMenu
from core.models.profile import CoreProfile
from core.models.venue import CoreVenue
from core.schemas.booking import (
    BookingGroupItem,
    BookingGroupMemberItem,
    HostBookingItem,
    PastBookingItem,
    PastBookingListResponse,
)
from core.schemas.booking_create import CreateHostBookingRequest, RebindGroupBookingRequest
from core.utils.booking_conflicts import assert_booking_allowed, assert_invitees_allowed
from core.utils.rsvp_hold import rsvp_deadline_for, venue_cutoff_at
from core.utils.cursor_pagination import paginate_slice

BookingListScope = str  # "all" | "solo" | "group"

PAST_BOOKING_STATUSES = (
    BookingStatus.COMPLETED,
    BookingStatus.CANCELLED,
    BookingStatus.NO_SHOW,
)
OPEN_BOOKING_STATUSES = (
    BookingStatus.DRAFT,
    BookingStatus.CONFIRMED,
)


def is_past_host_booking(
    scheduled_at: datetime,
    status: BookingStatus,
    now: datetime,
) -> bool:
    """True se la riga va nello storico: data passata e stato completed o cancelled.

    Lo stato del gruppo non entra nel filtro: un TAB chiuso resta consultabile.
    """
    return scheduled_at < now and status in PAST_BOOKING_STATUSES


def _scope_matches(item: PastBookingItem, scope: BookingListScope) -> bool:
    if scope == "all":
        return True
    if scope == "solo":
        return item.group is None
    if scope == "group":
        return item.group is not None
    return True


def _booking_sort_key(item: PastBookingItem) -> tuple:
    return (item.scheduled_at, item.id)


async def list_past_host_bookings(
    db: AsyncSession,
    user: AuthUser,
    *,
    now: datetime | None = None,
    limit: int | None = None,
    cursor: str | None = None,
    scope: BookingListScope = "all",
) -> PastBookingListResponse:
    """Prenotazioni passate come host o come membro di un TAB, dalla più recente."""
    moment = now if now is not None else datetime.now(UTC)
    host_rows = (
        await db.execute(
            select(CoreBooking, CoreVenue, CoreGroup)
            .join(CoreVenue, CoreVenue.id == CoreBooking.venue_id)
            .outerjoin(CoreGroup, CoreGroup.booking_id == CoreBooking.id)
            .where(
                CoreBooking.host_user_id == user.id,
                CoreBooking.scheduled_at < moment,
                CoreBooking.status.in_(PAST_BOOKING_STATUSES),
            )
        )
    ).all()
    member_rows = (
        await db.execute(
            select(CoreBooking, CoreVenue, CoreGroup)
            .join(CoreVenue, CoreVenue.id == CoreBooking.venue_id)
            .join(CoreGroup, CoreGroup.booking_id == CoreBooking.id)
            .join(CoreGroupMember, CoreGroupMember.group_id == CoreGroup.id)
            .where(
                CoreGroupMember.user_id == user.id,
                CoreBooking.scheduled_at < moment,
                CoreBooking.status.in_(PAST_BOOKING_STATUSES),
            )
        )
    ).all()
    items = await _booking_items(
        db,
        user,
        [*host_rows, *member_rows],
    )
    items.sort(key=_booking_sort_key, reverse=True)
    items = [row for row in items if _scope_matches(row, scope)]
    page, next_cursor, has_more = paginate_slice(
        items,
        limit=limit,
        cursor=cursor,
        key=_booking_sort_key,
        descending=True,
    )
    return PastBookingListResponse(
        bookings=page,
        next_cursor=next_cursor,
        has_more=has_more,
    )


async def list_open_host_bookings(
    db: AsyncSession,
    user: AuthUser,
    *,
    now: datetime | None = None,
    limit: int | None = None,
    cursor: str | None = None,
    scope: BookingListScope = "all",
) -> PastBookingListResponse:
    """Prenotazioni future aperte come host o come membro di gruppo."""
    moment = now if now is not None else datetime.now(UTC)
    await expire_stale_group_holds(db, now=moment)
    await db.commit()
    open_or_rebind = or_(
        CoreBooking.status.in_(OPEN_BOOKING_STATUSES),
        and_(
            CoreBooking.status == BookingStatus.CANCELLED,
            CoreBooking.party_kind == PartyKind.GROUP,
            CoreGroup.status == GroupStatus.OPEN,
        ),
    )
    host_rows = (
        await db.execute(
            select(CoreBooking, CoreVenue, CoreGroup)
            .join(CoreVenue, CoreVenue.id == CoreBooking.venue_id)
            .outerjoin(CoreGroup, CoreGroup.booking_id == CoreBooking.id)
            .where(
                CoreBooking.host_user_id == user.id,
                CoreBooking.scheduled_at > moment,
                open_or_rebind,
            )
        )
    ).all()
    member_rows = (
        await db.execute(
            select(CoreBooking, CoreVenue, CoreGroup)
            .join(CoreVenue, CoreVenue.id == CoreBooking.venue_id)
            .join(CoreGroup, CoreGroup.booking_id == CoreBooking.id)
            .join(CoreGroupMember, CoreGroupMember.group_id == CoreGroup.id)
            .where(
                CoreGroupMember.user_id == user.id,
                CoreBooking.scheduled_at > moment,
                open_or_rebind,
            )
        )
    ).all()
    items = await _booking_items(
        db,
        user,
        [*host_rows, *member_rows],
    )
    items.sort(key=_booking_sort_key)
    items = [row for row in items if _scope_matches(row, scope)]
    page, next_cursor, has_more = paginate_slice(
        items,
        limit=limit,
        cursor=cursor,
        key=_booking_sort_key,
        descending=False,
    )
    return PastBookingListResponse(
        bookings=page,
        next_cursor=next_cursor,
        has_more=has_more,
    )


async def create_host_booking(
    db: AsyncSession,
    user: AuthUser,
    body: CreateHostBookingRequest,
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """Registra un tavolo solo (``confirmed``) o un gruppo in bozza."""
    moment = now if now is not None else datetime.now(UTC)
    venue = await db.get(CoreVenue, body.venue_id)
    if venue is None or venue.status != VenueStatus.PUBLISHED:
        raise http_error_venue_not_found()
    menu = await _menu_for_booking(db, venue, body.menu_id)
    if menu is None:
        raise http_error_booking_menu()
    if body.party_size < 1 or body.party_size > MAX_PARTY_SIZE:
        raise http_error_booking_party()
    title = (body.group_title or "").strip()
    if body.party_kind == PartyKind.GROUP and not title:
        raise http_error_booking_party()
    if body.party_kind == PartyKind.GROUP and body.party_size < MIN_GROUP_PARTY_SIZE:
        raise http_error_booking_party()
    scheduled = body.scheduled_at
    if scheduled.tzinfo is None:
        scheduled = scheduled.replace(tzinfo=UTC)
    if scheduled.astimezone(UTC) <= moment.astimezone(UTC):
        raise http_error_booking_window()
    deadline = rsvp_deadline_for(scheduled.astimezone(UTC), moment.astimezone(UTC))
    if deadline is None:
        raise http_error_booking_cutoff()
    await assert_booking_allowed(
        db,
        user.id,
        venue_id=venue.id,
        menu_id=menu.id,
        scheduled_at=scheduled,
        now=moment,
    )
    invitees = (
        [
            invitee_id
            for invitee_id in dict.fromkeys(body.invitee_user_ids)
            if invitee_id != user.id
        ]
        if body.party_kind == PartyKind.GROUP
        else []
    )
    if invitees:
        await assert_invitees_allowed(
            db,
            invitees,
            menu_id=menu.id,
            scheduled_at=scheduled,
            now=moment,
        )
    needed = body.party_size
    if body.party_kind == PartyKind.GROUP:
        if len(invitees) > max(0, needed - 1):
            raise http_error_booking_capacity()
        needed = body.party_size
    booking = CoreBooking(
        venue_id=venue.id,
        menu_id=menu.id,
        host_user_id=user.id,
        party_kind=body.party_kind,
        status=(
            BookingStatus.DRAFT
            if body.party_kind == PartyKind.GROUP
            else BookingStatus.CONFIRMED
        ),
        scheduled_at=scheduled,
        party_size=needed,
        rsvp_deadline=deadline if body.party_kind == PartyKind.GROUP else None,
    )
    db.add(booking)
    await db.flush()
    group: CoreGroup | None = None
    if body.party_kind == PartyKind.GROUP:
        share = f"{venue.slug}-{secrets.token_hex(3)}"
        group = CoreGroup(
            booking_id=booking.id,
            host_user_id=user.id,
            share_code=share,
            title=title,
            status=GroupStatus.OPEN,
            visibility=body.group_visibility,
        )
        db.add(group)
        await db.flush()
        db.add(
            CoreGroupMember(
                group_id=group.id,
                user_id=user.id,
                role=GroupMemberRole.HOST,
            )
        )
        for invitee_id in invitees:
            if invitee_id == user.id:
                continue
            guest = await db.get(AuthUser, invitee_id)
            db.add(
                CoreGroupInvite(
                    group_id=group.id,
                    inviter_id=user.id,
                    invitee_id=invitee_id,
                    invitee_email=None if guest is None else str(guest.email),
                    status=GroupInviteStatus.PENDING,
                )
            )
    if group is not None:
        await release_group_booking_if_ready(db, group)
    await db.commit()
    await db.refresh(booking)
    if group is not None:
        await db.refresh(group)
    from notifications.services.hooks import after_host_booking_created

    await after_host_booking_created(db, booking=booking, host=user, group=group)
    return _item(booking, venue, group)


CANCELLABLE_STATUSES = (
    BookingStatus.DRAFT,
    BookingStatus.CONFIRMED,
)


async def expire_stale_group_holds(
    db: AsyncSession,
    *,
    now: datetime,
) -> None:
    """Libera i coperti dei TAB draft il cui hold o cutoff è scaduto."""
    moment = now.astimezone(UTC) if now.tzinfo else now.replace(tzinfo=UTC)
    rows = list(
        (
            await db.scalars(
                select(CoreBooking).where(
                    CoreBooking.party_kind == PartyKind.GROUP,
                    CoreBooking.status == BookingStatus.DRAFT,
                )
            )
        ).all()
    )
    for booking in rows:
        scheduled = booking.scheduled_at
        if scheduled.tzinfo is None:
            scheduled = scheduled.replace(tzinfo=UTC)
        deadline = booking.rsvp_deadline
        if deadline is not None and deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=UTC)
        past_hold = deadline is not None and deadline <= moment
        past_cutoff = moment >= venue_cutoff_at(scheduled)
        if past_hold or past_cutoff:
            booking.cancel()
    await db.flush()


async def release_group_booking_if_ready(
    db: AsyncSession,
    group: CoreGroup,
    *,
    now: datetime | None = None,
) -> None:
    """Manda il tavolo al locale solo se ogni invito è accettato prima del cutoff."""
    moment = now if now is not None else datetime.now(UTC)
    await expire_stale_group_holds(db, now=moment)
    invites = list(
        (
            await db.scalars(
                select(CoreGroupInvite).where(CoreGroupInvite.group_id == group.id),
            )
        ).all()
    )
    pending = [invite for invite in invites if invite.status == GroupInviteStatus.PENDING]
    if pending:
        return
    booking = await db.get(CoreBooking, group.booking_id)
    if booking is None or booking.status != BookingStatus.DRAFT:
        return
    scheduled = booking.scheduled_at
    if scheduled.tzinfo is None:
        scheduled = scheduled.replace(tzinfo=UTC)
    if moment.astimezone(UTC) >= venue_cutoff_at(scheduled.astimezone(UTC)):
        booking.cancel()
        await db.flush()
        return
    booking.confirm()
    await db.flush()
    from notifications.services.hooks import notify_booking_confirmed

    await notify_booking_confirmed(
        db,
        booking=booking,
        recipient_id=booking.host_user_id,
    )


async def cancel_host_booking(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
) -> HostBookingItem:
    """Annulla una prenotazione dell'host quando è ancora aperta."""
    booking = await db.get(CoreBooking, booking_id)
    if booking is None or booking.host_user_id != user.id:
        raise http_error_booking_not_found()
    if booking.status not in CANCELLABLE_STATUSES:
        raise http_error_booking_not_cancellable()
    booking.status = BookingStatus.CANCELLED
    await db.commit()
    await db.refresh(booking)
    from notifications.services.hooks import notify_booking_cancelled

    await notify_booking_cancelled(db, booking=booking, recipient_id=user.id)
    venue = await db.get(CoreVenue, booking.venue_id)
    if venue is None:
        raise http_error_booking_not_found()
    group = await db.scalar(
        select(CoreGroup).where(CoreGroup.booking_id == booking.id),
    )
    return _item(booking, venue, group)


async def rebind_group_booking(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
    body: RebindGroupBookingRequest,
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """Nuovo locale dopo uno hold scaduto. Il roster del TAB resta."""
    moment = now if now is not None else datetime.now(UTC)
    await expire_stale_group_holds(db, now=moment)
    booking = await db.get(CoreBooking, booking_id)
    if booking is None or booking.host_user_id != user.id:
        raise http_error_booking_not_found()
    group = await db.scalar(select(CoreGroup).where(CoreGroup.booking_id == booking.id))
    if (
        group is None
        or group.status != GroupStatus.OPEN
        or booking.party_kind != PartyKind.GROUP
        or booking.status != BookingStatus.CANCELLED
    ):
        raise http_error_booking_rebind()
    venue = await db.get(CoreVenue, body.venue_id)
    if venue is None or venue.status != VenueStatus.PUBLISHED:
        raise http_error_venue_not_found()
    menu = await _menu_for_booking(db, venue, body.menu_id)
    if menu is None:
        raise http_error_booking_menu()
    scheduled = body.scheduled_at
    if scheduled.tzinfo is None:
        scheduled = scheduled.replace(tzinfo=UTC)
    if scheduled.astimezone(UTC) <= moment.astimezone(UTC):
        raise http_error_booking_window()
    deadline = rsvp_deadline_for(scheduled.astimezone(UTC), moment.astimezone(UTC))
    if deadline is None:
        raise http_error_booking_cutoff()
    needed = body.party_size if body.party_size is not None else int(booking.party_size)
    if needed < 1:
        raise http_error_booking_party()
    await assert_booking_allowed(
        db,
        user.id,
        venue_id=venue.id,
        menu_id=menu.id,
        scheduled_at=scheduled,
        now=moment,
    )
    booking.venue_id = venue.id
    booking.menu_id = menu.id
    booking.scheduled_at = scheduled
    booking.party_size = needed
    booking.rsvp_deadline = deadline
    booking.status = BookingStatus.DRAFT
    await db.commit()
    await db.refresh(booking)
    await db.refresh(group)
    return _item(booking, venue, group)


async def _menu_for_booking(
    db: AsyncSession,
    venue: CoreVenue,
    menu_id: object,
) -> CoreVenueMenu | None:
    """Risolve il menu. Tollera id demo non ancora allineati nel seed."""
    menu = await db.get(CoreVenueMenu, menu_id)
    if menu is not None and menu.venue_id == venue.id and menu.is_published:
        return menu
    return await db.scalar(
        select(CoreVenueMenu)
        .where(
            CoreVenueMenu.venue_id == venue.id,
            CoreVenueMenu.is_published.is_(True),
        )
        .order_by(CoreVenueMenu.sort_order.asc())
        .limit(1),
    )


async def _booking_items(
    db: AsyncSession,
    user: AuthUser,
    rows: list[tuple[CoreBooking, CoreVenue, CoreGroup | None]],
) -> list[PastBookingItem]:
    members_map = await _members_by_group_ids(
        db,
        [group.id for _booking, _venue, group in rows if group is not None],
    )
    seen: set[object] = set()
    items: list[PastBookingItem] = []
    for booking, venue, group in rows:
        if booking.id in seen:
            continue
        seen.add(booking.id)
        members = members_map.get(group.id, []) if group is not None else []
        items.append(
            _item(
                booking,
                venue,
                group,
                is_host=booking.host_user_id == user.id,
                members=members,
            )
        )
    return items


async def _members_by_group_ids(
    db: AsyncSession,
    group_ids: list[object],
) -> dict[object, list[BookingGroupMemberItem]]:
    ids = list({group_id for group_id in group_ids if group_id is not None})
    if not ids:
        return {}
    rows = (
        await db.execute(
            select(CoreGroupMember, CoreProfile)
            .outerjoin(CoreProfile, CoreProfile.user_id == CoreGroupMember.user_id)
            .where(CoreGroupMember.group_id.in_(ids))
            .order_by(CoreGroupMember.joined_at.asc()),
        )
    ).all()
    grouped: dict[object, list[BookingGroupMemberItem]] = {}
    seated: dict[object, set[object]] = {}
    for member, profile in rows:
        name = profile.full_name if profile is not None else ""
        grouped.setdefault(member.group_id, []).append(
            BookingGroupMemberItem(
                user_id=member.user_id,
                display_name=name or "TABber",
                avatar_url=None if profile is None else profile.avatar_url,
                is_host=member.is_host,
                status="organizer" if member.is_host else "confirmed",
            )
        )
        seated.setdefault(member.group_id, set()).add(member.user_id)
    invite_rows = (
        await db.execute(
            select(CoreGroupInvite, CoreProfile)
            .outerjoin(
                CoreProfile,
                CoreProfile.user_id == CoreGroupInvite.invitee_id,
            )
            .where(
                CoreGroupInvite.group_id.in_(ids),
                CoreGroupInvite.status == GroupInviteStatus.PENDING,
            )
        )
    ).all()
    for invite, profile in invite_rows:
        user_id = invite.invitee_id
        if user_id is not None and user_id in seated.get(invite.group_id, set()):
            continue
        name = profile.full_name if profile is not None else ""
        if not name and invite.invitee_email:
            name = str(invite.invitee_email)
        grouped.setdefault(invite.group_id, []).append(
            BookingGroupMemberItem(
                user_id=user_id,
                display_name=name or "TABber",
                avatar_url=None if profile is None else profile.avatar_url,
                is_host=False,
                status="pending",
            )
        )
    return grouped


def _item(
    booking: CoreBooking,
    venue: CoreVenue,
    group: CoreGroup | None,
    *,
    is_host: bool = True,
    invite_pending: bool = False,
    members: list[BookingGroupMemberItem] | None = None,
) -> PastBookingItem:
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
        rsvp_deadline=booking.rsvp_deadline,
        note=booking.note,
        is_host=is_host,
        invite_pending=invite_pending,
        group=_group_item(group, members=members or []),
    )


def _group_item(
    group: CoreGroup | None,
    members: list[BookingGroupMemberItem] | None = None,
) -> BookingGroupItem | None:
    if group is None:
        return None
    return BookingGroupItem(
        id=group.id,
        booking_id=group.booking_id,
        host_user_id=group.host_user_id,
        share_code=group.share_code,
        status=group.status,
        visibility=group.visibility,
        title=group.title,
        members=members or [],
    )
