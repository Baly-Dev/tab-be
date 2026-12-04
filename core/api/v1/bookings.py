"""Prenotazioni passate dell'utente autenticato (host)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from core.schemas.booking import HostBookingItem, PastBookingListResponse
from core.schemas.booking_create import (
    ConvertBookingToGroupRequest,
    CreateHostBookingRequest,
    GroupCapacityItem,
    JoinGroupRequest,
)
from core.services.bookings_service import (
    BookingListScope,
    cancel_host_booking,
    create_host_booking,
    list_open_host_bookings,
    list_past_host_bookings,
)
from core.utils.cursor_pagination import clamp_limit
from core.services.groups_service import (
    convert_booking_to_group,
    group_capacity_for_booking,
    join_group_by_share_code,
    leave_group_booking,
)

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
    limit: int | None = Query(
        default=None,
        ge=1,
        le=50,
        description="Dimensione pagina. Omesso: intero storico (compatibilità).",
    ),
    cursor: str | None = Query(default=None, description="Cursore opaco dalla risposta precedente."),
    scope: BookingListScope = Query(
        default="all",
        pattern="^(all|solo|group)$",
        description="Filtra tavoli solo, TAB Group o entrambi.",
    ),
) -> PastBookingListResponse:
    """Tavoli dell'host con ``scheduled_at`` nel passato e stato completed o cancelled.

    Un TAB chiuso resta in elenco. Il solo non ha un gruppo.
    """
    try:
        page_limit = clamp_limit(limit) if limit is not None else None
        return await list_past_host_bookings(
            db,
            user,
            limit=page_limit,
            cursor=cursor,
            scope=scope,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load bookings",
            },
        ) from exc


@router.get(
    "/me/bookings/open",
    response_model=PastBookingListResponse,
    summary="Prenotazioni aperte",
    responses={401: {"description": "Non autenticato"}},
)
async def get_open_bookings(
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
    limit: int | None = Query(
        default=None,
        ge=1,
        le=50,
        description="Dimensione pagina. Omesso: elenco completo (compatibilità).",
    ),
    cursor: str | None = Query(default=None, description="Cursore opaco dalla risposta precedente."),
    scope: BookingListScope = Query(
        default="all",
        pattern="^(all|solo|group)$",
        description="Filtra tavoli solo, TAB Group o entrambi.",
    ),
) -> PastBookingListResponse:
    """Tavoli futuri aperti come host o come membro di un gruppo."""
    try:
        page_limit = clamp_limit(limit) if limit is not None else None
        return await list_open_host_bookings(
            db,
            user,
            limit=page_limit,
            cursor=cursor,
            scope=scope,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load bookings",
            },
        ) from exc


@router.post(
    "/me/bookings",
    response_model=HostBookingItem,
    status_code=status.HTTP_201_CREATED,
    summary="Richiedi un tavolo",
    responses={
        401: {"description": "Non autenticato"},
        404: {"description": "Locale o menu assente"},
        422: {"description": "Orario o tavolo non valido"},
    },
)
async def post_booking(
    body: CreateHostBookingRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Crea una prenotazione ``requested``. Il solo non ha gruppo."""
    try:
        return await create_host_booking(db, user, body)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to create booking",
            },
        ) from exc


@router.get(
    "/me/bookings/{booking_id}/group-capacity",
    response_model=GroupCapacityItem,
    summary="Posti invitabili su una prenotazione",
)
async def get_group_capacity(
    booking_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> GroupCapacityItem:
    """Capienza residua dello slot e se il tavolo solo può diventare un TAB."""
    try:
        return await group_capacity_for_booking(db, user, booking_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load capacity",
            },
        ) from exc


@router.post(
    "/me/bookings/{booking_id}/convert-to-group",
    response_model=HostBookingItem,
    summary="Trasforma un tavolo solo in un TAB",
)
async def post_convert_to_group(
    booking_id: uuid.UUID,
    body: ConvertBookingToGroupRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Stessa prenotazione, senza duplicati. Rispetta i coperti dello slot."""
    try:
        return await convert_booking_to_group(db, user, booking_id, body)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to convert booking",
            },
        ) from exc


@router.post(
    "/groups/join",
    response_model=HostBookingItem,
    summary="Entra in un TAB dal link",
)
async def post_join_group(
    body: JoinGroupRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Collega all'host e occupa un posto se c'è disponibilità."""
    try:
        return await join_group_by_share_code(db, user, body.share_code)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to join group",
            },
        ) from exc


@router.post(
    "/me/bookings/{booking_id}/leave-group",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Esci da un TAB",
    responses={
        401: {"description": "Non autenticato"},
        404: {"description": "TAB assente"},
        422: {"description": "Non puoi uscire"},
    },
)
async def post_leave_group_booking(
    booking_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> None:
    """Toglie l'ospite dal roster. La prenotazione dell'host resta attiva."""
    try:
        await leave_group_booking(db, user, booking_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to leave group",
            },
        ) from exc


@router.post(
    "/me/bookings/{booking_id}/cancel",
    response_model=HostBookingItem,
    summary="Annulla una prenotazione",
    responses={
        401: {"description": "Non autenticato"},
        404: {"description": "Prenotazione assente"},
        422: {"description": "Stato non annullabile"},
    },
)
async def post_cancel_booking(
    booking_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Porta la prenotazione a ``cancelled`` se era ``requested`` o ``confirmed``."""
    try:
        return await cancel_host_booking(db, user, booking_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to cancel booking",
            },
        ) from exc
