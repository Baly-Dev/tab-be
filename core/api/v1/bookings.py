"""Prenotazioni passate dell'utente autenticato (host)."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from core.schemas.booking import (
    GroupExploreListResponse,
    HostBookingItem,
    PastBookingListResponse,
)
from core.schemas.booking_create import (
    ConvertBookingToGroupRequest,
    CreateHostBookingRequest,
    GroupCapacityItem,
    InviteGroupMembersRequest,
    JoinGroupRequest,
    RebindGroupBookingRequest,
    RemoveGroupMemberRequest,
    UpdateGroupVisibilityRequest,
)
from core.services.bookings_service import (
    BookingListScope,
    cancel_host_booking,
    create_host_booking,
    list_open_host_bookings,
    list_past_host_bookings,
    rebind_group_booking,
)
from core.services.groups_explore_service import list_network_public_groups
from core.services.groups_service import (
    accept_group_invite,
    convert_booking_to_group,
    decline_group_invite,
    group_capacity_for_booking,
    invite_to_group_booking,
    join_group_by_share_code,
    join_public_group,
    leave_group_booking,
    preview_group_by_share_code,
    read_group_invite,
    remove_group_member_by_host,
    update_group_visibility,
)
from core.utils.cursor_pagination import clamp_limit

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
    """Crea una prenotazione ``confirmed``. Il solo non ha gruppo."""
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


@router.get(
    "/groups/explore",
    response_model=GroupExploreListResponse,
    summary="TAB pubblici nel network",
)
async def get_public_groups_explore(
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
    limit: int | None = Query(default=None, ge=1, le=30),
    cursor: str | None = Query(default=None),
) -> GroupExploreListResponse:
    """TAB pubblici ospitati da connessioni accettate, ancora aperti."""
    try:
        return await list_network_public_groups(db, user, limit=limit, cursor=cursor)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load public TABs",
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


@router.get(
    "/groups/join",
    response_model=HostBookingItem,
    summary="Anteprima di un TAB dal link",
)
async def get_join_group_preview(
    user: AuthenticatedUser,
    share_code: str = Query(..., min_length=1),
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Dettaglio del tavolo senza sedersi. Accetta solo con POST /groups/join."""
    try:
        return await preview_group_by_share_code(db, user, share_code)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load group invite",
            },
        ) from exc


@router.get(
    "/groups/{group_id}/invite",
    response_model=HostBookingItem,
    summary="Anteprima di un invito a un TAB",
)
async def get_group_invite(
    group_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
    share: str | None = Query(default=None),
) -> HostBookingItem:
    """Dettaglio del tavolo per membro, invitato o chi ha il link. Non siede."""
    try:
        return await read_group_invite(db, user, group_id, share_code=share)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load group invite",
            },
        ) from exc


@router.post(
    "/groups/{group_id}/accept",
    response_model=HostBookingItem,
    summary="Accetta un invito a un TAB",
)
async def post_accept_group_invite(
    group_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Siede l'invitato. Fallisce se l'invito non è più in sospeso."""
    try:
        return await accept_group_invite(db, user, group_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to accept group invite",
            },
        ) from exc


@router.post(
    "/groups/{group_id}/decline",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Rifiuta un invito a un TAB",
)
async def post_decline_group_invite(
    group_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> None:
    """Chiude l'invito senza aggiungere l'utente al roster."""
    try:
        await decline_group_invite(db, user, group_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to decline group invite",
            },
        ) from exc


@router.post(
    "/groups/{group_id}/join",
    response_model=HostBookingItem,
    summary="Entra in un TAB pubblico",
)
async def post_join_public_group(
    group_id: uuid.UUID,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Self-join quando il TAB è pubblico e l'host è nel network."""
    try:
        return await join_public_group(db, user, group_id)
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
    "/me/bookings/{booking_id}/group-visibility",
    response_model=HostBookingItem,
    summary="Cambia visibilità del TAB",
)
async def post_group_visibility(
    booking_id: uuid.UUID,
    body: UpdateGroupVisibilityRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Host: pubblico (Explore + network) o privato (solo inviti)."""
    try:
        return await update_group_visibility(db, user, booking_id, body)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to update TAB visibility",
            },
        ) from exc


@router.post(
    "/me/bookings/{booking_id}/group-invites",
    response_model=HostBookingItem,
    summary="Invita TABber dal network",
)
async def post_group_invites(
    booking_id: uuid.UUID,
    body: InviteGroupMembersRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Host o ospite: aggiunge inviti se restano coperti."""
    try:
        return await invite_to_group_booking(
            db,
            user,
            booking_id,
            body.invitee_user_ids,
        )
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to invite to group",
            },
        ) from exc


@router.post(
    "/me/bookings/{booking_id}/remove-group-member",
    response_model=HostBookingItem,
    summary="Rimuovi un TABber",
)
async def post_remove_group_member(
    booking_id: uuid.UUID,
    body: RemoveGroupMemberRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Solo l'host può rimuovere ospiti o annullare inviti in sospeso."""
    try:
        return await remove_group_member_by_host(
            db,
            user,
            booking_id,
            body.member_user_id,
        )
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to remove group member",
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
    "/me/bookings/{booking_id}/rebind",
    response_model=HostBookingItem,
    summary="Cambia locale dopo uno hold scaduto",
    responses={
        401: {"description": "Non autenticato"},
        404: {"description": "Prenotazione assente"},
        422: {"description": "Hold ancora attivo o orario troppo vicino"},
    },
)
async def post_rebind_booking(
    booking_id: uuid.UUID,
    body: RebindGroupBookingRequest,
    user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> HostBookingItem:
    """Riassegna venue e orario a un TAB il cui hold è scaduto."""
    try:
        return await rebind_group_booking(db, user, booking_id, body)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to rebind booking",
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
    """Porta la prenotazione a ``cancelled`` se era ``draft`` o ``confirmed``."""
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
