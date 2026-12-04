"""Conversione a TAB, capienza slot e adesione via link."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import (
    MIN_GROUP_PARTY_SIZE,
    BookingStatus,
    GroupInviteStatus,
    GroupMemberRole,
    GroupStatus,
    PartyKind,
)
from core.errors.booking_errors import (
    http_error_booking_not_cancellable,
    http_error_booking_not_found,
    http_error_group_already_member,
    http_error_group_convert_forbidden,
    http_error_group_full,
    http_error_group_invite_expired,
    http_error_group_invite_invalid,
    http_error_group_leave_forbidden,
)
from core.errors.venue_errors import http_error_venue_not_found
from core.models.booking import CoreBooking
from core.models.group import CoreGroup, CoreGroupInvite, CoreGroupMember
from core.models.venue import CoreVenue
from core.schemas.booking import HostBookingItem
from core.schemas.booking_create import ConvertBookingToGroupRequest, GroupCapacityItem
from core.services.bookings_service import (
    CANCELLABLE_STATUSES,
    _item,
    release_group_booking_if_ready,
)
from core.utils.booking_conflicts import assert_invitees_allowed
from core.utils.connections import ensure_accepted_connection
from core.utils.slot_capacity import invite_seat_limits

CONVERTIBLE = (BookingStatus.REQUESTED, BookingStatus.CONFIRMED)


async def group_capacity_for_booking(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
    *,
    now: datetime | None = None,
) -> GroupCapacityItem:
    """Quanti ospiti si possono ancora invitare su questa prenotazione."""
    booking = await _host_booking(db, user, booking_id)
    max_party, max_invitees, remaining_extra = await _limits(
        db,
        booking,
        grow=booking.party_kind == PartyKind.SOLO,
    )
    can_convert = (
        booking.party_kind == PartyKind.SOLO and booking.status in CONVERTIBLE
    )
    return GroupCapacityItem(
        can_convert=can_convert,
        party_size=int(booking.party_size),
        max_invitees=max_invitees,
        remaining_extra=remaining_extra,
        max_party=max_party,
    )


async def convert_booking_to_group(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
    body: ConvertBookingToGroupRequest,
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """Stessa prenotazione, ``party_kind=group``. Non crea un secondo tavolo."""
    moment = now if now is not None else datetime.now(UTC)
    booking = await _host_booking(db, user, booking_id)
    existing = await db.scalar(select(CoreGroup).where(CoreGroup.booking_id == booking.id))
    if existing is not None or booking.party_kind == PartyKind.GROUP:
        raise http_error_group_convert_forbidden()
    if booking.status not in CONVERTIBLE:
        raise http_error_group_convert_forbidden()
    max_party, max_invitees, _remaining = await _limits(db, booking, grow=True)
    invitees = [
        invitee_id
        for invitee_id in dict.fromkeys(body.invitee_user_ids)
        if invitee_id != user.id
    ]
    if len(invitees) > max_invitees:
        raise http_error_group_full()
    if invitees and booking.menu_id is not None:
        await assert_invitees_allowed(
            db,
            invitees,
            menu_id=booking.menu_id,
            scheduled_at=booking.scheduled_at,
            now=moment,
        )
    venue = await db.get(CoreVenue, booking.venue_id)
    if venue is None:
        raise http_error_venue_not_found()
    title = (body.group_title or "").strip() or f"Pranzo {venue.name}"
    booking.party_kind = PartyKind.GROUP
    booking.party_size = min(
        max_party,
        max(int(booking.party_size), 1 + len(invitees), MIN_GROUP_PARTY_SIZE),
    )
    share = f"{venue.slug}-{secrets.token_hex(3)}"
    group = CoreGroup(
        booking_id=booking.id,
        host_user_id=user.id,
        share_code=share,
        title=title,
        status=GroupStatus.OPEN,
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
    await db.commit()
    await db.refresh(booking)
    await db.refresh(group)
    from notifications.services.hooks import notify_tab_invites_for_group

    await notify_tab_invites_for_group(db, group=group, inviter=user)
    return _item(booking, venue, group)


async def join_group_by_share_code(
    db: AsyncSession,
    user: AuthUser,
    share_code: str,
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """Entra nel TAB, si collega all'host, occupa un posto se c'è."""
    moment = now if now is not None else datetime.now(UTC)
    code = (share_code or "").strip()
    if not code:
        raise http_error_group_invite_invalid()
    group = await db.scalar(select(CoreGroup).where(CoreGroup.share_code == code))
    if group is None:
        raise http_error_group_invite_invalid()
    booking = await db.get(CoreBooking, group.booking_id)
    if booking is None:
        raise http_error_group_invite_invalid()
    if booking.scheduled_at <= moment or group.status != GroupStatus.OPEN:
        raise http_error_group_invite_expired()
    if booking.host_user_id == user.id:
        raise http_error_group_already_member()
    member = await db.scalar(
        select(CoreGroupMember).where(
            CoreGroupMember.group_id == group.id,
            CoreGroupMember.user_id == user.id,
        ),
    )
    if member is not None:
        raise http_error_group_already_member()
    max_party, _max_invitees, _remaining = await _limits(db, booking)
    held = await _held_seats(db, group)
    if held >= max_party:
        raise http_error_group_full()
    if booking.menu_id is not None:
        await assert_invitees_allowed(
            db,
            [user.id],
            menu_id=booking.menu_id,
            scheduled_at=booking.scheduled_at,
            now=moment,
        )
    db.add(
        CoreGroupMember(
            group_id=group.id,
            user_id=user.id,
            role=GroupMemberRole.GUEST,
        )
    )
    invite = await db.scalar(
        select(CoreGroupInvite).where(
            CoreGroupInvite.group_id == group.id,
            CoreGroupInvite.invitee_id == user.id,
        ),
    )
    if invite is None:
        db.add(
            CoreGroupInvite(
                group_id=group.id,
                inviter_id=group.host_user_id,
                invitee_id=user.id,
                invitee_email=str(user.email) if user.email else None,
                status=GroupInviteStatus.ACCEPTED,
                responded_at=moment,
            )
        )
    elif invite.status == GroupInviteStatus.PENDING:
        invite.accept(moment)
    needed = held + 1
    if int(booking.party_size) < needed:
        booking.party_size = min(needed, max_party)
    await ensure_accepted_connection(
        db,
        user.id,
        group.host_user_id,
        initiated_by_id=group.host_user_id,
    )
    await release_group_booking_if_ready(db, group)
    await db.commit()
    await db.refresh(booking)
    venue = await db.get(CoreVenue, booking.venue_id)
    if venue is None:
        raise http_error_venue_not_found()
    await db.refresh(group)
    return _item(booking, venue, group)


async def leave_group_booking(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
    *,
    now: datetime | None = None,
) -> None:
    """Rimuove un ospite dal TAB senza annullare la prenotazione dell'host."""
    moment = now if now is not None else datetime.now(UTC)
    booking = await db.get(CoreBooking, booking_id)
    if booking is None:
        raise http_error_booking_not_found()
    if booking.host_user_id == user.id:
        raise http_error_group_leave_forbidden()
    if booking.party_kind != PartyKind.GROUP:
        raise http_error_group_leave_forbidden()
    if booking.status not in CANCELLABLE_STATUSES:
        raise http_error_booking_not_cancellable()
    if booking.scheduled_at <= moment:
        raise http_error_group_invite_expired()
    group = await db.scalar(select(CoreGroup).where(CoreGroup.booking_id == booking.id))
    if group is None or group.status != GroupStatus.OPEN:
        raise http_error_group_leave_forbidden()
    member = await db.scalar(
        select(CoreGroupMember).where(
            CoreGroupMember.group_id == group.id,
            CoreGroupMember.user_id == user.id,
        ),
    )
    if member is None or member.role == GroupMemberRole.HOST:
        raise http_error_group_leave_forbidden()
    await db.delete(member)
    invite = await db.scalar(
        select(CoreGroupInvite).where(
            CoreGroupInvite.group_id == group.id,
            CoreGroupInvite.invitee_id == user.id,
        ),
    )
    if invite is not None and invite.status == GroupInviteStatus.ACCEPTED:
        invite.decline(moment)
    held = await _held_seats(db, group)
    if int(booking.party_size) > held:
        booking.party_size = max(held, MIN_GROUP_PARTY_SIZE)
    await db.commit()


async def _host_booking(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
) -> CoreBooking:
    booking = await db.get(CoreBooking, booking_id)
    if booking is None or booking.host_user_id != user.id:
        raise http_error_booking_not_found()
    return booking


async def _held_seats(db: AsyncSession, group: CoreGroup) -> int:
    """Host, ospiti già nel TAB e inviti ancora in attesa."""
    member_ids = {
        member.user_id
        for member in (
            await db.scalars(
                select(CoreGroupMember).where(CoreGroupMember.group_id == group.id),
            )
        ).all()
    }
    pending_ids = {
        invite.invitee_id
        for invite in (
            await db.scalars(
                select(CoreGroupInvite).where(
                    CoreGroupInvite.group_id == group.id,
                    CoreGroupInvite.status == GroupInviteStatus.PENDING,
                    CoreGroupInvite.invitee_id.is_not(None),
                ),
            )
        ).all()
        if invite.invitee_id is not None
    }
    return len(member_ids | pending_ids)


async def _limits(
    db: AsyncSession,
    booking: CoreBooking,
    *,
    grow: bool = False,
) -> tuple[int, int, int]:
    del db
    return invite_seat_limits(party_size=int(booking.party_size), grow=grow)
