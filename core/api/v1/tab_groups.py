"""API TAB Group persistenti."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from core.schemas.tab_group import (
    CreateTabGroupRequest,
    JoinTabGroupRequest,
    TabGroupItem,
    TabGroupListResponse,
    UpdateTabGroupRequest,
)
from core.services.tab_groups_service import (
    create_tab_group,
    delete_tab_group,
    get_tab_group,
    join_tab_group_by_share_code,
    list_tab_groups,
    update_tab_group,
)

router = APIRouter()


@router.get(
    "",
    response_model=TabGroupListResponse,
    summary="Elenco TAB Group",
)
async def get_tab_groups(
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> TabGroupListResponse:
    """Cerchi persistenti di cui l'utente fa parte."""
    try:
        return await list_tab_groups(db, user)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "internal_error", "message": "Unable to list TAB Groups"},
        ) from exc


@router.post(
    "",
    response_model=TabGroupItem,
    status_code=status.HTTP_201_CREATED,
    summary="Crea TAB Group",
)
async def post_tab_group(
    body: CreateTabGroupRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> TabGroupItem:
    """Crea un cerchio senza aprire un TAB."""
    try:
        return await create_tab_group(
            db,
            user,
            title=body.title,
            member_ids=body.member_ids,
        )
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "internal_error", "message": "Unable to create TAB Group"},
        ) from exc


@router.post(
    "/join",
    response_model=TabGroupItem,
    summary="Entra in un TAB Group dal link",
)
async def post_join_tab_group(
    body: JoinTabGroupRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> TabGroupItem:
    """Adesione pubblica via share code."""
    try:
        return await join_tab_group_by_share_code(db, user, body.share_code)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "internal_error", "message": "Unable to join TAB Group"},
        ) from exc


@router.get(
    "/{tab_group_id}",
    response_model=TabGroupItem,
    summary="Dettaglio TAB Group",
)
async def get_tab_group_item(
    tab_group_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> TabGroupItem:
    """Cerchio visibile a host e membri."""
    try:
        return await get_tab_group(db, user, tab_group_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "internal_error", "message": "Unable to load TAB Group"},
        ) from exc


@router.patch(
    "/{tab_group_id}",
    response_model=TabGroupItem,
    summary="Aggiorna TAB Group",
)
async def patch_tab_group(
    tab_group_id: uuid.UUID,
    body: UpdateTabGroupRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> TabGroupItem:
    """Host: nome e membri."""
    try:
        return await update_tab_group(
            db,
            user,
            tab_group_id,
            title=body.title,
            member_ids=body.member_ids,
        )
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "internal_error", "message": "Unable to update TAB Group"},
        ) from exc


@router.delete(
    "/{tab_group_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Elimina o esci dal TAB Group",
)
async def remove_tab_group(
    tab_group_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> None:
    """Host elimina; membro esce."""
    try:
        await delete_tab_group(db, user, tab_group_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"code": "internal_error", "message": "Unable to leave TAB Group"},
        ) from exc
