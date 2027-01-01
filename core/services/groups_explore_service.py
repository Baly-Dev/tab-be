"""TAB pubblici visibili nel network per explore."""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import (
    BookingStatus,
    GroupStatus,
    GroupVisibility,
    PartyKind,
    VenueStatus,
)
from core.models.booking import CoreBooking
from core.models.group import CoreGroup, CoreGroupMember
from core.models.profile import CoreProfile
from core.models.venue import CoreVenue
from core.schemas.booking import BookingGroupMemberItem, GroupExploreItem, GroupExploreListResponse
from core.services.bookings_service import (
    _members_by_group_ids,
    expire_stale_group_holds,
)
from core.services.groups_service import _held_seats, _limits
from core.utils.connections import load_accepted_neighbor_ids
from core.utils.cursor_pagination import clamp_limit, paginate_slice
from services.storage import public_asset_url

_OPEN_BOOKING = (BookingStatus.DRAFT, BookingStatus.CONFIRMED)


async def list_network_public_groups(
    db: AsyncSession,
    user: AuthUser,
    *,
    limit: int | None = None,
    cursor: str | None = None,
    now: datetime | None = None,
) -> GroupExploreListResponse:
    """TAB aperti e pubblici ospitati da connessioni accettate."""
    moment = now if now is not None else datetime.now(UTC)
    await expire_stale_group_holds(db, now=moment)
    await db.commit()
    page_limit = clamp_limit(limit, default=15, maximum=30)
    neighbors = await load_accepted_neighbor_ids(db, user.id)
    host_ids = {*neighbors, user.id}

    rows = (
        await db.execute(
            select(CoreGroup, CoreBooking, CoreVenue, CoreProfile)
            .join(CoreBooking, CoreBooking.id == CoreGroup.booking_id)
            .join(CoreVenue, CoreVenue.id == CoreBooking.venue_id)
            .outerjoin(CoreProfile, CoreProfile.user_id == CoreGroup.host_user_id)
            .where(
                CoreGroup.visibility == GroupVisibility.PUBLIC,
                CoreGroup.status == GroupStatus.OPEN,
                CoreBooking.party_kind == PartyKind.GROUP,
                CoreBooking.status.in_(_OPEN_BOOKING),
                CoreBooking.scheduled_at > moment,
                CoreVenue.status == VenueStatus.PUBLISHED,
                CoreGroup.host_user_id.in_(host_ids),
            )
            .order_by(CoreBooking.scheduled_at.asc(), CoreGroup.id.asc()),
        )
    ).all()

    member_group_ids = set(
        (
            await db.scalars(
                select(CoreGroupMember.group_id).where(
                    CoreGroupMember.user_id == user.id,
                ),
            )
        ).all(),
    )
    members_map = await _members_by_group_ids(db, [group.id for group, *_ in rows])

    items: list[GroupExploreItem] = []
    for group, booking, venue, profile in rows:
        held = await _held_seats(db, group)
        max_party, _max_invitees, _remaining = await _limits(
            db,
            booking,
            grow=True,
            roster_held=held,
        )
        seats_available = max(0, max_party - held)
        name = profile.full_name if profile is not None else ""
        host_name = name or "TABber"
        host_avatar = (
            None if profile is None else public_asset_url(profile.avatar_url)
        )
        members = _explore_faces(
            members_map.get(group.id, []),
            host_name=host_name,
            host_avatar_url=host_avatar,
        )
        items.append(
            GroupExploreItem(
                id=group.id,
                booking_id=group.booking_id,
                title=group.title,
                host_user_id=group.host_user_id,
                host_display_name=host_name,
                host_avatar_url=host_avatar,
                venue_id=venue.id,
                venue_name=venue.name,
                venue_slug=venue.slug,
                scheduled_at=booking.scheduled_at,
                party_size=int(booking.party_size),
                seated_count=held,
                seats_available=seats_available,
                viewer_is_member=group.id in member_group_ids,
                members=members,
            )
        )

    def _sort_key(item: GroupExploreItem) -> tuple:
        return (item.scheduled_at, str(item.id))

    page, next_cursor, has_more = paginate_slice(
        items,
        limit=page_limit,
        cursor=cursor,
        key=_sort_key,
        descending=False,
    )
    return GroupExploreListResponse(
        groups=page,
        next_cursor=next_cursor,
        has_more=has_more,
    )


def _explore_faces(
    members: list[BookingGroupMemberItem],
    *,
    host_name: str,
    host_avatar_url: str | None,
) -> list[BookingGroupMemberItem]:
    """Host first, public avatar URLs, host face if the roster is empty."""
    faces = [
        member.model_copy(
            update={
                "avatar_url": (
                    None
                    if not member.avatar_url
                    else public_asset_url(member.avatar_url)
                ),
            },
        )
        for member in members
    ]
    faces.sort(key=lambda member: (not member.is_host, member.display_name.lower()))
    if not faces:
        faces.append(
            BookingGroupMemberItem(
                display_name=host_name,
                avatar_url=host_avatar_url,
                is_host=True,
                status="organizer",
            ),
        )
    return faces