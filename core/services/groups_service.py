"""Conversione a TAB, capienza slot e adesione via link."""

from __future__ import annotations

import secrets
from datetime import UTC, datetime

from sqlalchemy import select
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
)
from core.errors.booking_errors import (
    http_error_booking_capacity,
    http_error_booking_not_cancellable,
    http_error_booking_not_found,
    http_error_group_already_member,
    http_error_group_convert_forbidden,
    http_error_group_full,
    http_error_group_invite_expired,
    http_error_group_invite_invalid,
    http_error_group_join_forbidden,
    http_error_group_leave_forbidden,
    http_error_group_remove_forbidden,
    http_error_group_slot_full,
    http_error_group_visibility_forbidden,
)
from core.errors.venue_errors import http_error_venue_not_found
from core.models.booking import CoreBooking
from core.models.group import CoreGroup, CoreGroupInvite, CoreGroupMember
from core.models.venue import CoreVenue
from core.schemas.booking import HostBookingItem
from core.schemas.booking_create import (
    ConvertBookingToGroupRequest,
    GroupCapacityItem,
    UpdateGroupVisibilityRequest,
)
from core.services.bookings_service import (
    CANCELLABLE_STATUSES,
    _item,
    _members_by_group_ids,
    expire_stale_group_holds,
    release_group_booking_if_ready,
)
from core.utils.booking_conflicts import assert_invitees_allowed
from core.utils.connections import ensure_accepted_connection, load_accepted_neighbor_ids
from core.utils.slot_capacity import (
    invite_seat_limits,
    occupied_covers,
    slot_covers_total,
)

CONVERTIBLE = (BookingStatus.CONFIRMED,)


def _no_group_seat_error(*, remaining_extra: int, party_size: int) -> Exception:
    """Slot del locale pieno vs TAB già al massimo coperti."""
    if remaining_extra < 1 and party_size < MAX_PARTY_SIZE:
        return http_error_group_slot_full()
    if party_size >= MAX_PARTY_SIZE:
        return http_error_booking_capacity()
    return http_error_group_full()


async def group_capacity_for_booking(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
    *,
    now: datetime | None = None,
) -> GroupCapacityItem:
    """Quanti ospiti si possono ancora invitare su questa prenotazione."""
    del now
    booking_row = await db.get(CoreBooking, booking_id)
    if booking_row is None:
        raise http_error_booking_not_found()
    if booking_row.party_kind == PartyKind.GROUP:
        booking, group = await _group_access(db, user, booking_id)
        held = await _held_seats(db, group)
        max_party, _max_invitees, remaining_extra = await _limits(
            db,
            booking,
            grow=True,
            roster_held=held,
        )
        invite_headroom = max(0, max_party - held)
        return GroupCapacityItem(
            can_convert=False,
            party_size=int(booking.party_size),
            max_invitees=invite_headroom,
            remaining_extra=remaining_extra,
            max_party=max_party,
        )
    booking = await _host_booking(db, user, booking_id)
    max_party, max_invitees, remaining_extra = await _limits(
        db,
        booking,
        grow=True,
    )
    can_convert = booking.party_kind == PartyKind.SOLO and booking.status in CONVERTIBLE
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
        raise _no_group_seat_error(
            remaining_extra=_remaining,
            party_size=int(booking.party_size),
        )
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


async def _seat_user_on_group(
    db: AsyncSession,
    user: AuthUser,
    group: CoreGroup,
    booking: CoreBooking,
    *,
    moment: datetime,
) -> HostBookingItem:
    await expire_stale_group_holds(db, now=moment)
    await db.refresh(booking)
    if (
        booking.scheduled_at <= moment
        or group.status != GroupStatus.OPEN
        or booking.status == BookingStatus.CANCELLED
    ):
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
    held = await _held_seats(db, group)
    max_party, _max_invitees, _remaining = await _limits(
        db,
        booking,
        grow=True,
        roster_held=held,
    )
    if held >= max_party:
        raise _no_group_seat_error(
            remaining_extra=_remaining,
            party_size=int(booking.party_size),
        )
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
    return await _seat_user_on_group(db, user, group, booking, moment=moment)


async def join_public_group(
    db: AsyncSession,
    user: AuthUser,
    group_id: object,
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """Self-join su TAB pubblico tra connessioni accettate col host."""
    moment = now if now is not None else datetime.now(UTC)
    group = await db.get(CoreGroup, group_id)
    if group is None or group.visibility != GroupVisibility.PUBLIC:
        raise http_error_group_join_forbidden()
    booking = await db.get(CoreBooking, group.booking_id)
    if booking is None:
        raise http_error_group_join_forbidden()
    if user.id != group.host_user_id:
        neighbors = await load_accepted_neighbor_ids(db, user.id)
        if group.host_user_id not in neighbors:
            raise http_error_group_join_forbidden()
    return await _seat_user_on_group(db, user, group, booking, moment=moment)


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


async def invite_to_group_booking(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
    invitee_user_ids: list[object],
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """Qualsiasi TABber può invitare dal network se restano posti."""
    moment = now if now is not None else datetime.now(UTC)
    await expire_stale_group_holds(db, now=moment)
    booking, group = await _group_access(db, user, booking_id)
    if booking.status not in CANCELLABLE_STATUSES:
        raise http_error_booking_not_cancellable()
    if booking.scheduled_at <= moment or group.status != GroupStatus.OPEN:
        raise http_error_group_invite_expired()
    invitees = [
        invitee_id
        for invitee_id in dict.fromkeys(invitee_user_ids)
        if invitee_id != user.id
    ]
    if not invitees:
        raise http_error_group_full()
    held = await _held_seats(db, group)
    max_party, _max_invitees, _remaining = await _limits(
        db,
        booking,
        grow=True,
        roster_held=held,
    )
    headroom = max(0, max_party - held)
    if len(invitees) > headroom:
        raise _no_group_seat_error(
            remaining_extra=_remaining,
            party_size=int(booking.party_size),
        )
    seated_ids = {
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
    blocked = seated_ids | pending_ids
    invitees = [invitee_id for invitee_id in invitees if invitee_id not in blocked]
    if not invitees:
        raise http_error_group_already_member()
    if booking.menu_id is not None:
        await assert_invitees_allowed(
            db,
            invitees,
            menu_id=booking.menu_id,
            scheduled_at=booking.scheduled_at,
            now=moment,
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
    needed = held + len(invitees)
    if int(booking.party_size) < needed:
        booking.party_size = min(needed, max_party)
    await db.commit()
    await db.refresh(booking)
    await db.refresh(group)
    venue = await db.get(CoreVenue, booking.venue_id)
    if venue is None:
        raise http_error_venue_not_found()
    from notifications.services.hooks import notify_tab_invites_for_group

    await notify_tab_invites_for_group(db, group=group, inviter=user)
    members_map = await _members_by_group_ids(db, [group.id])
    return _item(booking, venue, group, members=members_map.get(group.id, []))


async def remove_group_member_by_host(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
    member_user_id: object,
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """L'host toglie un ospite o annulla un invito ancora in sospeso."""
    moment = now if now is not None else datetime.now(UTC)
    booking = await _host_booking(db, user, booking_id)
    if booking.party_kind != PartyKind.GROUP:
        raise http_error_group_remove_forbidden()
    if booking.status not in CANCELLABLE_STATUSES:
        raise http_error_booking_not_cancellable()
    if booking.scheduled_at <= moment:
        raise http_error_group_invite_expired()
    if member_user_id == user.id:
        raise http_error_group_remove_forbidden()
    group = await db.scalar(select(CoreGroup).where(CoreGroup.booking_id == booking.id))
    if group is None or group.status != GroupStatus.OPEN:
        raise http_error_group_remove_forbidden()
    member = await db.scalar(
        select(CoreGroupMember).where(
            CoreGroupMember.group_id == group.id,
            CoreGroupMember.user_id == member_user_id,
        ),
    )
    if member is not None and member.role == GroupMemberRole.HOST:
        raise http_error_group_remove_forbidden()
    removed = False
    if member is not None:
        await db.delete(member)
        removed = True
    invite = await db.scalar(
        select(CoreGroupInvite).where(
            CoreGroupInvite.group_id == group.id,
            CoreGroupInvite.invitee_id == member_user_id,
        ),
    )
    if invite is not None:
        if invite.status in (GroupInviteStatus.PENDING, GroupInviteStatus.ACCEPTED):
            invite.decline(moment)
        removed = True
    if not removed:
        raise http_error_group_remove_forbidden()
    held = await _held_seats(db, group)
    if int(booking.party_size) > held:
        booking.party_size = max(held, MIN_GROUP_PARTY_SIZE)
    await release_group_booking_if_ready(db, group)
    await db.commit()
    await db.refresh(booking)
    await db.refresh(group)
    venue = await db.get(CoreVenue, booking.venue_id)
    if venue is None:
        raise http_error_venue_not_found()
    members_map = await _members_by_group_ids(db, [group.id])
    return _item(booking, venue, group, members=members_map.get(group.id, []))


async def update_group_visibility(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
    body: UpdateGroupVisibilityRequest,
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """Solo l'host cambia visibilità su un TAB ancora aperto."""
    moment = now if now is not None else datetime.now(UTC)
    booking = await _host_booking(db, user, booking_id)
    if booking.party_kind != PartyKind.GROUP:
        raise http_error_group_visibility_forbidden()
    if booking.status not in CANCELLABLE_STATUSES:
        raise http_error_booking_not_cancellable()
    if booking.scheduled_at <= moment:
        raise http_error_group_invite_expired()
    group = await db.scalar(select(CoreGroup).where(CoreGroup.booking_id == booking.id))
    if group is None or group.status != GroupStatus.OPEN:
        raise http_error_group_visibility_forbidden()
    group.visibility = body.visibility
    await db.commit()
    await db.refresh(booking)
    await db.refresh(group)
    venue = await db.get(CoreVenue, booking.venue_id)
    if venue is None:
        raise http_error_venue_not_found()
    members_map = await _members_by_group_ids(db, [group.id])
    return _item(booking, venue, group, members=members_map.get(group.id, []))


async def _group_access(
    db: AsyncSession,
    user: AuthUser,
    booking_id: object,
) -> tuple[CoreBooking, CoreGroup]:
    """Host o TABber già nel gruppo."""
    booking = await db.get(CoreBooking, booking_id)
    if booking is None or booking.party_kind != PartyKind.GROUP:
        raise http_error_booking_not_found()
    group = await db.scalar(select(CoreGroup).where(CoreGroup.booking_id == booking.id))
    if group is None:
        raise http_error_booking_not_found()
    if booking.host_user_id == user.id:
        return booking, group
    member = await db.scalar(
        select(CoreGroupMember).where(
            CoreGroupMember.group_id == group.id,
            CoreGroupMember.user_id == user.id,
        ),
    )
    if member is None:
        raise http_error_booking_not_found()
    return booking, group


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
    roster_held: int = 0,
) -> tuple[int, int, int]:
    covers_total = await slot_covers_total(
        db,
        booking.venue_id,
        booking.scheduled_at,
    )
    occupied = await occupied_covers(db, booking.venue_id, booking.scheduled_at)
    return invite_seat_limits(
        party_size=int(booking.party_size),
        occupied=occupied,
        covers_total=covers_total,
        grow=grow,
        roster_held=roster_held,
    )


def classify_group_viewer(
    *,
    is_member: bool,
    has_pending_invite: bool,
    share_matches: bool,
    public_visible: bool = False,
) -> str:
    """Come il viewer può vedere questo TAB: membro, invitato, pubblico, oppure no."""
    if is_member:
        return "member"
    if has_pending_invite or share_matches:
        return "invite"
    if public_visible:
        return "public"
    return "none"


async def _pending_invite_for_viewer(
    db: AsyncSession,
    user: AuthUser,
    group_id: object,
) -> tuple[CoreGroup, CoreGroupInvite, CoreBooking, CoreVenue]:
    """TAB visibile solo a chi ha un invito ancora in sospeso."""
    group = await db.get(CoreGroup, group_id)
    if group is None:
        raise http_error_group_invite_invalid()
    invite = await db.scalar(
        select(CoreGroupInvite).where(
            CoreGroupInvite.group_id == group.id,
            CoreGroupInvite.invitee_id == user.id,
            CoreGroupInvite.status == GroupInviteStatus.PENDING,
        ),
    )
    if invite is None:
        raise http_error_group_invite_invalid()
    booking = await db.get(CoreBooking, group.booking_id)
    if booking is None:
        raise http_error_group_invite_invalid()
    venue = await db.get(CoreVenue, booking.venue_id)
    if venue is None:
        raise http_error_venue_not_found()
    return group, invite, booking, venue


async def _group_booking_venue(
    db: AsyncSession,
    group_id: object,
) -> tuple[CoreGroup, CoreBooking, CoreVenue]:
    group = await db.get(CoreGroup, group_id)
    if group is None:
        raise http_error_group_invite_invalid()
    booking = await db.get(CoreBooking, group.booking_id)
    if booking is None:
        raise http_error_group_invite_invalid()
    venue = await db.get(CoreVenue, booking.venue_id)
    if venue is None:
        raise http_error_venue_not_found()
    return group, booking, venue


async def read_group_invite(
    db: AsyncSession,
    user: AuthUser,
    group_id: object,
    share_code: str | None = None,
) -> HostBookingItem:
    """Dettaglio del TAB: membro, invitato in sospeso, o anteprima dal link."""
    group, booking, venue = await _group_booking_venue(db, group_id)
    member = await db.scalar(
        select(CoreGroupMember).where(
            CoreGroupMember.group_id == group.id,
            CoreGroupMember.user_id == user.id,
        ),
    )
    pending = await db.scalar(
        select(CoreGroupInvite).where(
            CoreGroupInvite.group_id == group.id,
            CoreGroupInvite.invitee_id == user.id,
            CoreGroupInvite.status == GroupInviteStatus.PENDING,
        ),
    )
    offered = (share_code or "").strip()
    share_matches = bool(offered) and offered == (group.share_code or "").strip()
    neighbors = await load_accepted_neighbor_ids(db, user.id)
    public_visible = (
        group.visibility == GroupVisibility.PUBLIC
        and group.status == GroupStatus.OPEN
        and booking.scheduled_at > datetime.now(UTC)
        and (user.id == group.host_user_id or group.host_user_id in neighbors)
    )
    access = classify_group_viewer(
        is_member=member is not None,
        has_pending_invite=pending is not None,
        share_matches=share_matches,
        public_visible=public_visible,
    )
    if access == "none":
        raise http_error_group_invite_invalid()
    members = (await _members_by_group_ids(db, [group.id])).get(group.id, [])
    is_host = group.host_user_id == user.id
    invite_pending = access in {"invite", "public"}
    item = _item(
        booking,
        venue,
        group,
        is_host=is_host,
        invite_pending=invite_pending,
        members=members,
    )
    if item.group is None:
        raise http_error_group_invite_invalid()
    if invite_pending:
        return item.model_copy(
            update={"group": item.group.model_copy(update={"share_code": None})},
        )
    return item


async def preview_group_by_share_code(
    db: AsyncSession,
    user: AuthUser,
    share_code: str,
) -> HostBookingItem:
    """Anteprima dal link, senza sedersi al tavolo."""
    code = (share_code or "").strip()
    if not code:
        raise http_error_group_invite_invalid()
    group = await db.scalar(select(CoreGroup).where(CoreGroup.share_code == code))
    if group is None:
        raise http_error_group_invite_invalid()
    return await read_group_invite(db, user, group.id, share_code=code)


async def accept_group_invite(
    db: AsyncSession,
    user: AuthUser,
    group_id: object,
    *,
    now: datetime | None = None,
) -> HostBookingItem:
    """Accetta l'invito di rete e siede l'utente al tavolo."""
    moment = now if now is not None else datetime.now(UTC)
    group, _invite, booking, _venue = await _pending_invite_for_viewer(db, user, group_id)
    seated = await _seat_user_on_group(db, user, group, booking, moment=moment)
    members = (await _members_by_group_ids(db, [group.id])).get(group.id, [])
    if seated.group is None:
        return seated
    return seated.model_copy(
        update={"group": seated.group.model_copy(update={"members": members})},
    )


async def decline_group_invite(
    db: AsyncSession,
    user: AuthUser,
    group_id: object,
    *,
    now: datetime | None = None,
) -> None:
    """Rifiuta un invito ancora in sospeso, senza sedersi al tavolo."""
    moment = now if now is not None else datetime.now(UTC)
    _group, invite, _booking, _venue = await _pending_invite_for_viewer(db, user, group_id)
    invite.decline(moment)
    await db.commit()
