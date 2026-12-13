"""Trigger notifiche dai service di dominio (V1)."""

from __future__ import annotations

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import GroupInviteStatus, NotificationType, PartyKind
from core.models.booking import CoreBooking
from core.models.group import CoreGroup, CoreGroupInvite
from core.models.connection import CoreProfileConnection
from core.models.venue import CoreVenue
from notifications.services.dispatch import schedule_notification
from notifications.services.payloads import (
    booking_payload,
    connection_payload,
    snapshot_actor,
    tab_invite_payload,
)


async def notify_connection_requested(
    db: AsyncSession,
    *,
    connection: CoreProfileConnection,
    actor: AuthUser,
    recipient: AuthUser,
) -> None:
    actor_snapshot = await snapshot_actor(db, actor.id)
    schedule_notification(
        user_id=recipient.id,
        notification_type=NotificationType.CONNECTION_REQUEST,
        payload=connection_payload(
            connection_id=connection.id,
            actor=actor_snapshot,
            deep_link=f"/people/{actor.username}",
        ),
        dedup_key=f"connection_request:{connection.id}",
    )


async def notify_connection_accepted(
    db: AsyncSession,
    *,
    connection: CoreProfileConnection,
    accepter: AuthUser,
    recipient_id: uuid.UUID,
) -> None:
    actor_snapshot = await snapshot_actor(db, accepter.id)
    schedule_notification(
        user_id=recipient_id,
        notification_type=NotificationType.CONNECTION_ACCEPTED,
        payload=connection_payload(
            connection_id=connection.id,
            actor=actor_snapshot,
            deep_link=f"/people/{accepter.username}",
        ),
        dedup_key=f"connection_accepted:{connection.id}",
    )


async def notify_welcome(user_id: uuid.UUID) -> None:
    schedule_notification(
        user_id=user_id,
        notification_type=NotificationType.WELCOME,
        payload={"deep_link": "/explore"},
        dedup_key=f"welcome:{user_id}",
    )


async def notify_booking_confirmed(
    db: AsyncSession,
    *,
    booking: CoreBooking,
    recipient_id: uuid.UUID,
) -> None:
    venue = await db.get(CoreVenue, booking.venue_id)
    venue_name = str(venue.name) if venue is not None else None
    schedule_notification(
        user_id=recipient_id,
        notification_type=NotificationType.BOOKING_CONFIRMED,
        payload=booking_payload(
            booking_id=booking.id,
            venue_name=venue_name,
            deep_link=f"/bookings/{booking.id}",
        ),
        dedup_key=f"booking_confirmed:{booking.id}",
    )


async def notify_booking_cancelled(
    db: AsyncSession,
    *,
    booking: CoreBooking,
    recipient_id: uuid.UUID,
) -> None:
    venue = await db.get(CoreVenue, booking.venue_id)
    venue_name = str(venue.name) if venue is not None else None
    schedule_notification(
        user_id=recipient_id,
        notification_type=NotificationType.BOOKING_CANCELLED,
        payload=booking_payload(
            booking_id=booking.id,
            venue_name=venue_name,
            deep_link=f"/bookings/{booking.id}",
        ),
        dedup_key=f"booking_cancelled:{booking.id}",
    )


async def notify_tab_invites_for_group(
    db: AsyncSession,
    *,
    group: CoreGroup,
    inviter: AuthUser,
) -> None:
    actor_snapshot = await snapshot_actor(db, inviter.id)
    booking = await db.get(CoreBooking, group.booking_id)
    venue = await db.get(CoreVenue, booking.venue_id) if booking is not None else None
    venue_name = str(venue.name) if venue is not None else None
    scheduled_at = booking.scheduled_at if booking is not None else None
    timezone = str(venue.timezone) if venue is not None and venue.timezone else None
    share_code = (group.share_code or "").strip()
    deep_link = f"/groups/{group.id}"
    if share_code:
        deep_link = f"{deep_link}?share={share_code}"
    invites = list(
        (
            await db.scalars(
                select(CoreGroupInvite).where(
                    CoreGroupInvite.group_id == group.id,
                    CoreGroupInvite.status == GroupInviteStatus.PENDING,
                ),
            )
        ).all()
    )
    for invite in invites:
        if invite.invitee_id is None:
            continue
        schedule_notification(
            user_id=invite.invitee_id,
            notification_type=NotificationType.TAB_INVITE,
            payload=tab_invite_payload(
                invite_id=invite.id,
                group_id=group.id,
                actor=actor_snapshot,
                tab_title=str(group.title) if group.title else None,
                venue_name=venue_name,
                deep_link=deep_link,
                share_code=share_code or None,
                scheduled_at=scheduled_at,
                timezone=timezone,
            ),
            dedup_key=f"tab_invite:{invite.id}",
        )


async def after_host_booking_created(
    db: AsyncSession,
    *,
    booking: CoreBooking,
    host: AuthUser,
    group: CoreGroup | None,
) -> None:
    if booking.party_kind == PartyKind.SOLO and booking.is_open:
        await notify_booking_confirmed(db, booking=booking, recipient_id=host.id)
        return
    if group is not None:
        await notify_tab_invites_for_group(db, group=group, inviter=host)