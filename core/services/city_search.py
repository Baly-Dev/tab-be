"""City autocomplete via OpenStreetMap Nominatim."""

from __future__ import annotations

import logging
from typing import Any

import httpx

from core.schemas.location import CitySearchResponse, CitySuggestionItem

logger = logging.getLogger(__name__)

_NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
_USER_AGENT = "TAB/1.0 (signup; contact: dev@tab.local)"

_FALLBACK_CITIES: list[tuple[str, str]] = [
    ("Milano", "Italia"),
    ("Roma", "Italia"),
    ("Torino", "Italia"),
    ("Napoli", "Italia"),
    ("Bologna", "Italia"),
    ("Firenze", "Italia"),
    ("Genova", "Italia"),
    ("Palermo", "Italia"),
    ("Bari", "Italia"),
    ("Catania", "Italia"),
    ("Verona", "Italia"),
    ("Padova", "Italia"),
    ("Parma", "Italia"),
    ("Brescia", "Italia"),
    ("Modena", "Italia"),
]


def _city_from_item(item: dict[str, Any]) -> str | None:
    address = item.get("address")
    if isinstance(address, dict):
        for key in ("city", "town", "village", "municipality", "hamlet"):
            value = address.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    name = item.get("name")
    if isinstance(name, str) and name.strip():
        return name.strip()
    return None


def _country_from_item(item: dict[str, Any]) -> str | None:
    address = item.get("address")
    if not isinstance(address, dict):
        return None
    for key in ("country",):
        value = address.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


def _label(name: str, country: str | None) -> str:
    if country:
        return f"{name}, {country}"
    return name


def _fallback_search(query: str, *, limit: int) -> CitySearchResponse:
    needle = query.strip().casefold()
    if len(needle) < 2:
        return CitySearchResponse(items=[])
    items: list[CitySuggestionItem] = []
    for name, country in _FALLBACK_CITIES:
        if needle in name.casefold() or name.casefold().startswith(needle):
            items.append(
                CitySuggestionItem(name=name, country=country, label=_label(name, country)),
            )
        if len(items) >= limit:
            break
    return CitySearchResponse(items=items)


async def search_cities(query: str, *, limit: int = 8) -> CitySearchResponse:
    """Return city suggestions for [query]. Uses Nominatim, then a local fallback."""
    trimmed = query.strip()
    if len(trimmed) < 2:
        return CitySearchResponse(items=[])
    capped = max(1, min(limit, 12))
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(
                _NOMINATIM_URL,
                params={
                    "q": trimmed,
                    "format": "json",
                    "addressdetails": 1,
                    "limit": capped * 2,
                    "featuretype": "city",
                },
                headers={"User-Agent": _USER_AGENT},
            )
            response.raise_for_status()
            payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("city search nominatim failed: %s", exc)
        return _fallback_search(trimmed, limit=capped)

    if not isinstance(payload, list):
        return _fallback_search(trimmed, limit=capped)

    seen: set[tuple[str, str]] = set()
    items: list[CitySuggestionItem] = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        name = _city_from_item(row)
        if not name:
            continue
        country = _country_from_item(row)
        key = (name.casefold(), (country or "").casefold())
        if key in seen:
            continue
        seen.add(key)
        items.append(CitySuggestionItem(name=name, country=country, label=_label(name, country)))
        if len(items) >= capped:
            break

    if not items:
        return _fallback_search(trimmed, limit=capped)
    return CitySearchResponse(items=items)