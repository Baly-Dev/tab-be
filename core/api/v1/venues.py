"""Catalogo pubblicato dei locali."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.helpers import AuthenticatedUser
from config.db import get_async_db
from core.schemas.venue_catalog import VenueCatalogListResponse, VenueDetailResponse
from core.services.venue_catalog_service import get_published_venue_by_slug, list_published_venues
from core.utils.cursor_pagination import CATALOG_DEFAULT_PAGE_SIZE, CATALOG_MAX_PAGE_SIZE, clamp_limit

router = APIRouter()


@router.get(
    "",
    response_model=VenueCatalogListResponse,
    summary="Catalogo locali pubblicati",
)
async def get_venue_catalog(
    _user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
    limit: int | None = Query(
        default=CATALOG_DEFAULT_PAGE_SIZE,
        ge=1,
        le=CATALOG_MAX_PAGE_SIZE,
        description="Numero di card per pagina.",
    ),
    cursor: str | None = Query(default=None, description="Cursore opaco dalla risposta precedente."),
) -> VenueCatalogListResponse:
    """Locali visibili in explore, caricati a blocchi."""
    try:
        page_limit = clamp_limit(
            limit,
            default=CATALOG_DEFAULT_PAGE_SIZE,
            maximum=CATALOG_MAX_PAGE_SIZE,
        )
        return await list_published_venues(db, limit=page_limit, cursor=cursor)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load venues",
            },
        ) from exc


@router.get(
    "/{slug}",
    response_model=VenueDetailResponse,
    summary="Dettaglio locale pubblicato",
)
async def get_venue_detail(
    slug: str,
    _user: AuthenticatedUser,
    db: AsyncSession = Depends(get_async_db),
) -> VenueDetailResponse:
    """Scheda completa del locale, con menu e galleria."""
    try:
        return await get_published_venue_by_slug(db, slug)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={
                "code": "internal_error",
                "message": "Unable to load venue",
            },
        ) from exc