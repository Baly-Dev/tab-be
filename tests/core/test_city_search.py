import asyncio

import httpx
import pytest

from core.services.city_search import _fallback_search, search_cities


def test_fallback_search_requires_two_chars() -> None:
    assert _fallback_search("m", limit=8).items == []


def test_fallback_search_finds_milano() -> None:
    result = _fallback_search("mil", limit=3)
    assert len(result.items) >= 1
    assert result.items[0].name == "Milano"


def test_search_cities_short_query() -> None:
    result = asyncio.run(search_cities("m"))
    assert result.items == []


def test_search_cities_uses_fallback_when_nominatim_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_args):
            return None

        async def get(self, *_args, **_kwargs):
            raise httpx.ConnectError("offline")

    monkeypatch.setattr(
        "core.services.city_search.httpx.AsyncClient",
        lambda **_kwargs: FakeClient(),
    )
    result = asyncio.run(search_cities("mil", limit=3))
    assert len(result.items) == 1
    assert result.items[0].name == "Milano"