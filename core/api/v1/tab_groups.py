"""API TAB Group persistenti."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from core.schemas.tab_group import CreateTabGroupRequest, TabGroupItem, TabGroupListResponse
from core.services.tab_groups_service import create_tab_group, list_tab_groups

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
