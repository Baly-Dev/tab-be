"""Registrazione token FCM."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from notifications.schemas.devices import RegisterPushDeviceRequest, RegisterPushDeviceResponse
from notifications.services.devices_service import remove_device, upsert_device

router = APIRouter()


@router.put(
    "/devices",
    response_model=RegisterPushDeviceResponse,
    status_code=status.HTTP_200_OK,
    summary="Registra token push",
)
async def put_push_device(
    body: RegisterPushDeviceRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> RegisterPushDeviceResponse:
    await upsert_device(
        db,
        user,
        token=body.token,
        platform=body.platform,
        locale=body.locale,
    )
    return RegisterPushDeviceResponse()


@router.delete(
    "/devices",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Rimuove token push (logout o disattivazione)",
)
async def delete_push_device(
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
    token: str = Query(min_length=10, max_length=4096),
) -> None:
    await remove_device(db, user, token=token)