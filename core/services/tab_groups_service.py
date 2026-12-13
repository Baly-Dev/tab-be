"""TAB Group persistenti: template da cui aprire i TAB."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import ConnectionStatus
from core.models.profile import CoreProfile
from core.models.tab_group import CoreTabGroup, CoreTabGroupMember
from core.schemas.connection import ConnectionPeerResponse
from core.schemas.tab_group import TabGroupItem, TabGroupListResponse
from core.utils.connections import ensure_accepted_connection, get_connection_between


def _http_error(code: str, message: str, code_status: int = status.HTTP_400_BAD_REQUEST) -> HTTPException:
    return HTTPException(status_code=code_status, detail={"code": code, "message": message})


async def list_tab_groups(db: AsyncSession, viewer: AuthUser) -> TabGroupListResponse:
    """Cerchi in cui il viewer è host o membro."""
    member_group_ids = select(CoreTabGroupMember.tab_group_id).where(
        CoreTabGroupMember.user_id == viewer.id,
    )
    rows = list(
        (
            await db.scalars(
                select(CoreTabGroup)
                .where(
                    or_(
                        CoreTabGroup.host_user_id == viewer.id,
                        CoreTabGroup.id.in_(member_group_ids),
                    ),
                )
                .order_by(CoreTabGroup.updated_at.desc(), CoreTabGroup.id.desc()),
            )
        ).all(),
    )
    items = [await _item(db, row, viewer.id) for row in rows]
    return TabGroupListResponse(items=items)


async def create_tab_group(
    db: AsyncSession,
    viewer: AuthUser,
    *,
    title: str,
    member_ids: list[uuid.UUID],
) -> TabGroupItem:
    """Crea il cerchio. I membri devono essere connessioni accettate."""
    cleaned = title.strip()
    if len(cleaned) < 2:
        raise _http_error("tab_group_title_invalid", "Give the TAB Group a name.")
    unique_ids: list[uuid.UUID] = []
    seen: set[uuid.UUID] = set()
    for member_id in member_ids:
        if member_id == viewer.id or member_id in seen:
            continue
        seen.add(member_id)
        unique_ids.append(member_id)
    for member_id in unique_ids:
        connection = await get_connection_between(db, viewer.id, member_id)
        if connection is None or connection.status != ConnectionStatus.ACCEPTED:
            raise _http_error(
                "tab_group_member_not_connected",
                "You can only add TABbers from your network.",
            )
    group = CoreTabGroup(host_user_id=viewer.id, title=cleaned)
    db.add(group)
    await db.flush()
    await _ensure_share_code(db, group)
    db.add(CoreTabGroupMember(tab_group_id=group.id, user_id=viewer.id))
    for member_id in unique_ids:
        db.add(CoreTabGroupMember(tab_group_id=group.id, user_id=member_id))
    await db.commit()
    await db.refresh(group)
    return await _item(db, group, viewer.id)


async def get_tab_group(db: AsyncSession, viewer: AuthUser, tab_group_id: uuid.UUID) -> TabGroupItem:
    """Dettaglio se il viewer è host o membro."""
    group = await _visible_group(db, viewer.id, tab_group_id)
    if group is None:
        raise _http_error("tab_group_not_found", "TAB Group not found.", status.HTTP_404_NOT_FOUND)
    return await _item(db, group, viewer.id)


async def update_tab_group(
    db: AsyncSession,
    viewer: AuthUser,
    tab_group_id: uuid.UUID,
    *,
    title: str,
    member_ids: list[uuid.UUID],
) -> TabGroupItem:
    """Host only: rinomina e sostituisce i membri (l'host resta)."""
    group = await _visible_group(db, viewer.id, tab_group_id)
    if group is None:
        raise _http_error("tab_group_not_found", "TAB Group not found.", status.HTTP_404_NOT_FOUND)
    if group.host_user_id != viewer.id:
        raise _http_error("tab_group_forbidden", "Only the host can edit this TAB Group.", status.HTTP_403_FORBIDDEN)
    cleaned = title.strip()
    if len(cleaned) < 2:
        raise _http_error("tab_group_title_invalid", "Give the TAB Group a name.")
    unique_ids: list[uuid.UUID] = []
    seen: set[uuid.UUID] = set()
    for member_id in member_ids:
        if member_id == viewer.id or member_id in seen:
            continue
        seen.add(member_id)
        unique_ids.append(member_id)
    for member_id in unique_ids:
        connection = await get_connection_between(db, viewer.id, member_id)
        if connection is None or connection.status != ConnectionStatus.ACCEPTED:
            raise _http_error(
                "tab_group_member_not_connected",
                "You can only add TABbers from your network.",
            )
    group.title = cleaned
    group.updated_at = datetime.now(timezone.utc)
    await db.execute(
        delete(CoreTabGroupMember).where(
            CoreTabGroupMember.tab_group_id == group.id,
            CoreTabGroupMember.user_id != viewer.id,
        ),
    )
    for member_id in unique_ids:
        db.add(CoreTabGroupMember(tab_group_id=group.id, user_id=member_id))
    await db.commit()
    await db.refresh(group)
    return await _item(db, group, viewer.id)


async def delete_tab_group(db: AsyncSession, viewer: AuthUser, tab_group_id: uuid.UUID) -> None:
    """L'host elimina il cerchio; un membro esce."""
    group = await _visible_group(db, viewer.id, tab_group_id)
    if group is None:
        raise _http_error("tab_group_not_found", "TAB Group not found.", status.HTTP_404_NOT_FOUND)
    if group.host_user_id == viewer.id:
        await db.delete(group)
    else:
        await db.execute(
            delete(CoreTabGroupMember).where(
                CoreTabGroupMember.tab_group_id == group.id,
                CoreTabGroupMember.user_id == viewer.id,
            ),
        )
        group.updated_at = datetime.now(timezone.utc)
    await db.commit()


async def join_tab_group_by_share_code(
    db: AsyncSession,
    viewer: AuthUser,
    share_code: str,
) -> TabGroupItem:
    """Entra nel cerchio dal link. Collega all'host se non è bloccato."""
    code = (share_code or "").strip()
    if not code:
        raise _http_error("tab_group_invite_invalid", "This invite is not valid.", status.HTTP_404_NOT_FOUND)
    group = await db.scalar(select(CoreTabGroup).where(CoreTabGroup.share_code == code))
    if group is None:
        raise _http_error("tab_group_invite_invalid", "This invite is not valid.", status.HTTP_404_NOT_FOUND)
    if viewer.id != group.host_user_id:
        member = await db.scalar(
            select(CoreTabGroupMember.id).where(
                CoreTabGroupMember.tab_group_id == group.id,
                CoreTabGroupMember.user_id == viewer.id,
            ),
        )
        if member is None:
            db.add(CoreTabGroupMember(tab_group_id=group.id, user_id=viewer.id))
            group.updated_at = datetime.now(timezone.utc)
        await ensure_accepted_connection(
            db,
            viewer.id,
            group.host_user_id,
            initiated_by_id=group.host_user_id,
        )
        await db.commit()
        await db.refresh(group)
    return await _item(db, group, viewer.id)


async def _ensure_share_code(db: AsyncSession, group: CoreTabGroup) -> str:
    existing = (group.share_code or "").strip()
    if existing:
        return existing
    for _ in range(8):
        code = f"tg-{secrets.token_hex(4)}"
        taken = await db.scalar(
            select(CoreTabGroup.id).where(CoreTabGroup.share_code == code),
        )
        if taken is None:
            group.share_code = code
            return code
    raise _http_error("tab_group_share_failed", "Could not create an invite link.")


async def _visible_group(
    db: AsyncSession,
    viewer_id: uuid.UUID,
    tab_group_id: uuid.UUID,
) -> CoreTabGroup | None:
    group = await db.get(CoreTabGroup, tab_group_id)
    if group is None:
        return None
    if group.host_user_id == viewer_id:
        return group
    member = await db.scalar(
        select(CoreTabGroupMember.id).where(
            CoreTabGroupMember.tab_group_id == group.id,
            CoreTabGroupMember.user_id == viewer_id,
        ),
    )
    if member is None:
        return None
    return group


async def _item(db: AsyncSession, group: CoreTabGroup, viewer_id: uuid.UUID) -> TabGroupItem:
    missing_share = not (group.share_code or "").strip()
    share = await _ensure_share_code(db, group)
    if missing_share:
        await db.commit()
        await db.refresh(group)
        share = (group.share_code or share).strip()
    member_ids = list(
        (
            await db.scalars(
                select(CoreTabGroupMember.user_id).where(
                    CoreTabGroupMember.tab_group_id == group.id,
                ),
            )
        ).all(),
    )
    ordered = [group.host_user_id]
    for member_id in member_ids:
        if member_id != group.host_user_id:
            ordered.append(member_id)
    members = [await _peer(db, user_id) for user_id in ordered]
    members = [peer for peer in members if peer is not None]
    return TabGroupItem(
        id=group.id,
        title=group.title,
        host_user_id=group.host_user_id,
        viewer_is_host=group.host_user_id == viewer_id,
        share_code=share,
        members=members,
    )


async def _peer(db: AsyncSession, user_id: uuid.UUID) -> ConnectionPeerResponse | None:
    user = await db.get(AuthUser, user_id)
    if user is None:
        return None
    profile = await db.get(CoreProfile, user_id)
    return ConnectionPeerResponse(
        id=user.id,
        username=str(user.username),
        first_name=str(profile.first_name) if profile is not None else None,
        last_name=str(profile.last_name) if profile is not None else None,
        avatar_url=profile.avatar_url if profile is not None else None,
        current_job_position=(
            str(profile.current_job_position)
            if profile is not None and profile.current_job_position
            else None
        ),
        residence_city=(
            str(profile.residence_city)
            if profile is not None and profile.residence_city
            else None
        ),
    )
