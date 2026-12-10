"""Public location helpers."""

from __future__ import annotations

from fastapi import APIRouter, Query

from core.schemas.location import CitySearchResponse
from core.services.city_search import search_cities

router = APIRouter()


@router.get("/cities", response_model=CitySearchResponse)
async def cities_autocomplete(
    q: str = Query(
        min_length=1,
        max_length=80,
        description="City prefix (min 2 characters after trim).",
    ),
    limit: int = Query(default=8, ge=1, le=12),
) -> CitySearchResponse:
    """City autocomplete for signup and profile."""
    return await search_cities(q, limit=limit)