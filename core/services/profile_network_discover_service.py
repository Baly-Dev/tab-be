"""Network espanso sul profilo di un contatto: 1°, 2° grado e TAB in comune."""

from __future__ import annotations

import uuid

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config import UserStatus
from config.constants import ConnectionStatus
from core.models.connection import CoreProfileConnection
from core.models.group import CoreGroupMember
from core.models.profile import CoreProfile
from core.schemas.profile_network_discover import (
    ProfileNetworkDiscoverItem,
    ProfileNetworkRelationship,
)
from core.schemas.public_profile import ViewerConnectionContext
from core.utils.connections import load_accepted_neighbor_ids

_REL_RANK: dict[ProfileNetworkRelationship, int] = {
    "mutual": 0,
    "connection": 1,
    "shared_group": 2,
    "second_degree": 3,
}

_MAX_SECOND_DEGREE = 80
_MAX_BRIDGE_NEIGHBORS = 48


async def list_profile_network_discover(
    db: AsyncSession,
    viewer: AuthUser,
    subject: AuthUser,
) -> list[ProfileNetworkDiscoverItem]:
    """Peers del subject più 2° grado e co-membri TAB, deduplicati per id."""
    rel_by_id: dict[uuid.UUID, ProfileNetworkRelationship] = {}

    rows = list(
        (await db.scalars(
            select(CoreProfileConnection)
            .where(
                or_(
                    CoreProfileConnection.user_low_id == subject.id,
                    CoreProfileConnection.user_high_id == subject.id,
                ),
                CoreProfileConnection.status == ConnectionStatus.ACCEPTED,
            )
            .order_by(CoreProfileConnection.updated_at.desc())
        )).all()
    )
    subject_peer_ids = [
        row.user_high_id if row.user_low_id == subject.id else row.user_low_id
        for row in rows
    ]

    viewer_neighbors = await load_accepted_neighbor_ids(db, viewer.id)
    subject_neighbors = await load_accepted_neighbor_ids(db, subject.id)

    for peer_id in subject_peer_ids:
        if peer_id in {viewer.id, subject.id}:
            continue
        rel_by_id[peer_id] = (
            "mutual" if peer_id in viewer_neighbors else "connection"
        )

    exclude = viewer_neighbors | subject_neighbors | {viewer.id, subject.id}

    for peer_id in await _shared_group_peer_ids(db, viewer.id, subject.id, exclude):
        _merge_rel(rel_by_id, peer_id, "shared_group")

    for peer_id in await _second_degree_peer_ids(db, subject.id, exclude):
        _merge_rel(rel_by_id, peer_id, "second_degree")

    peer_ids = list(rel_by_id.keys())
    items = await _hydrate_discover_items(db, viewer, rel_by_id, peer_ids)
    items.sort(key=_sort_key)
    return items


def _merge_rel(
    rel_by_id: dict[uuid.UUID, ProfileNetworkRelationship],
    peer_id: uuid.UUID,
    relationship: ProfileNetworkRelationship,
) -> None:
    current = rel_by_id.get(peer_id)
    if current is None or _REL_RANK[relationship] < _REL_RANK[current]:
        rel_by_id[peer_id] = relationship


async def _shared_group_peer_ids(
    db: AsyncSession,
    viewer_id: uuid.UUID,
    subject_id: uuid.UUID,
    exclude: set[uuid.UUID],
) -> set[uuid.UUID]:
    viewer_groups = set(
        (
            await db.scalars(
                select(CoreGroupMember.group_id).where(
                    CoreGroupMember.user_id == viewer_id
                )
            )
        ).all()
    )
    if not viewer_groups:
        return set()
    subject_groups = set(
        (
            await db.scalars(
                select(CoreGroupMember.group_id).where(
                    CoreGroupMember.user_id == subject_id
                )
            )
        ).all()
    )
    shared_groups = viewer_groups & subject_groups
    if not shared_groups:
        return set()

    member_ids = (
        await db.scalars(
            select(CoreGroupMember.user_id)
            .where(CoreGroupMember.group_id.in_(shared_groups))
            .distinct()
        )
    ).all()
    return {
        user_id
        for user_id in member_ids
        if user_id not in exclude and user_id not in {viewer_id, subject_id}
    }


async def _second_degree_peer_ids(
    db: AsyncSession,
    subject_id: uuid.UUID,
    exclude: set[uuid.UUID],
) -> list[uuid.UUID]:
    subject_neighbors = await load_accepted_neighbor_ids(db, subject_id)
    bridges = [n for n in subject_neighbors if n != subject_id][:_MAX_BRIDGE_NEIGHBORS]
    found: list[uuid.UUID] = []
    seen: set[uuid.UUID] = set(exclude)
    for bridge_id in bridges:
        neighbors = await load_accepted_neighbor_ids(db, bridge_id)
        for peer_id in neighbors:
            if peer_id in seen:
                continue
            seen.add(peer_id)
            found.append(peer_id)
            if len(found) >= _MAX_SECOND_DEGREE:
                return found
    return found


async def _hydrate_discover_items(
    db: AsyncSession,
    viewer: AuthUser,
    rel_by_id: dict[uuid.UUID, ProfileNetworkRelationship],
    peer_ids: list[uuid.UUID],
) -> list[ProfileNetworkDiscoverItem]:
    if not peer_ids:
        return []

    users_by_id = {
        user.id: user
        for user in (await db.scalars(select(AuthUser).where(AuthUser.id.in_(peer_ids)))).all()
    }
    profiles_by_id = {
        profile.user_id: profile
        for profile in (
            await db.scalars(select(CoreProfile).where(CoreProfile.user_id.in_(peer_ids)))
        ).all()
    }
    other_ids = [peer_id for peer_id in peer_ids if peer_id != viewer.id]
    viewer_links: dict[uuid.UUID, CoreProfileConnection] = {}
    if other_ids:
        for link in (await db.scalars(
            select(CoreProfileConnection).where(
                or_(
                    and_(
                        CoreProfileConnection.user_low_id == viewer.id,
                        CoreProfileConnection.user_high_id.in_(other_ids),
                    ),
                    and_(
                        CoreProfileConnection.user_high_id == viewer.id,
                        CoreProfileConnection.user_low_id.in_(other_ids),
                    ),
                )
            )
        )).all():
            other_id = link.user_high_id if link.user_low_id == viewer.id else link.user_low_id
            viewer_links[other_id] = link

    items: list[ProfileNetworkDiscoverItem] = []
    for peer_id in peer_ids:
        user = users_by_id.get(peer_id)
        if user is None or user.status != UserStatus.ACTIVE:
            continue
        link = viewer_links.get(peer_id)
        if link is not None and link.status == ConnectionStatus.BLOCKED:
            continue
        profile = profiles_by_id.get(peer_id)
        is_self = peer_id == viewer.id
        connection = None
        if not is_self and link is not None:
            connection = ViewerConnectionContext(
                connection_id=link.id,
                status=link.status,
                initiated_by_viewer=link.initiated_by_id == viewer.id,
            )
        items.append(
            ProfileNetworkDiscoverItem(
                id=user.id,
                username=str(user.username),
                first_name=str(profile.first_name) if profile is not None and profile.first_name else None,
                last_name=str(profile.last_name) if profile is not None and profile.last_name else None,
                avatar_url=profile.avatar_url if profile is not None else None,
                is_self=is_self,
                connection=connection,
                relationship=rel_by_id[peer_id],
            )
        )
    return items


def _sort_key(item: ProfileNetworkDiscoverItem) -> tuple[int, str]:
    return (_REL_RANK.get(item.relationship, 9), item.username)