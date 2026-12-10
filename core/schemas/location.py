"""City suggestions for signup and profile."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CitySuggestionItem(BaseModel):
    """One city row for autocomplete."""

    name: str = Field(min_length=1, max_length=200)
    country: str | None = Field(default=None, max_length=120)
    label: str = Field(min_length=1, max_length=260)


class CitySearchResponse(BaseModel):
    """Autocomplete matches for a query string."""

    items: list[CitySuggestionItem]