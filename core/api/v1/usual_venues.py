"""Ristoranti abituali dell'utente autenticato. Sono preferiti, non prenotazioni."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from core.schemas.usual_venue import (
    SaveUsualVenueRequest,
    UsualVenueItem,
    UsualVenueListResponse,
)
from core.services.usual_venues_service import (
    list_usual_venues,
    remove_usual_venue,
    save_usual_venue,
)

router = APIRouter()


@router.get(
    "/me/usual-venues",
    response_model=UsualVenueListResponse,
    summary="Ristoranti abituali",
)
async def get_usual_venues(
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> UsualVenueListResponse:
    """Locali salvati come preferiti. Lista vuota se non ne ha scelti."""
    try:
        return await list_usual_venues(db, user)
    except SQLAlchemyError as exc:
        raise _unavailable() from exc


@router.post(
    "/me/usual-venues",
    response_model=UsualVenueItem,
    summary="Salva un ristorante abituale",
    responses={404: {"description": "Locale assente o non pubblicato"}},
)
async def post_usual_venue(
    body: SaveUsualVenueRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> UsualVenueItem:
    """Idempotente: salvarlo due volte restituisce la stessa scheda."""
    try:
        return await save_usual_venue(db, user, body.venue_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise _unavailable() from exc


@router.delete(
    "/me/usual-venues/{venue_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Rimuovi un ristorante abituale",
)
async def delete_usual_venue(
    venue_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> Response:
    """Se il locale non era tra i preferiti, risponde comunque 204."""
    try:
        await remove_usual_venue(db, user, venue_id)
    except SQLAlchemyError as exc:
        raise _unavailable() from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _unavailable() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        detail={
            "code": "internal_error",
            "message": "Unable to update usual restaurants",
        },
    )
