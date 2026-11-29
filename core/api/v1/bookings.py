"""Prenotazioni passate dell'utente autenticato (host)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from core.schemas.booking import PastBookingListResponse
from core.services.bookings_service import list_past_host_bookings

router = APIRouter()


@router.get(
    "/me/bookings",
    response_model=PastBookingListResponse,
    summary="Prenotazioni passate",
    responses={401: {"description": "Non autenticato"}},
)
async def get_past_bookings(
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> PastBookingListResponse:
    """Tavoli dell'host con ``scheduled_at`` nel passato e stato completed o cancelled.

    Un TAB chiuso resta in elenco. Il solo non ha un gruppo.
    """
    try:
        return await list_past_host_bookings(db, user)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load bookings",
            },
        ) from exc
