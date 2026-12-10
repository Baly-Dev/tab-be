"""Prezzo medio a coperta e fascia 1–4, allineati a TheFork / OpenTable."""

from __future__ import annotations

from decimal import Decimal

from config.constants import VenuePriceBand
from core.models.menu import CoreVenueMenu

# TheFork IT/FR diner buckets on average cover (euros). Upper bound exclusive
# except the last band. OpenTable uses the same unit: meal for one, no alcohol,
# tax, or tip — our ``price_amount`` is that cover.
_BAND_2_MIN = Decimal("20")
_BAND_3_MIN = Decimal("40")
_BAND_4_MIN = Decimal("60")


def average_cover(menus: list[CoreVenueMenu]) -> Decimal | None:
    """Media delle carte pubblicate con prezzo. La flash usa il prezzo live."""
    amounts = [
        menu.price_amount
        for menu in menus
        if menu.is_published and menu.price_amount is not None
    ]
    if not amounts:
        return None
    return sum(amounts, Decimal("0")) / Decimal(len(amounts))


def price_band_for_cover(amount: Decimal) -> VenuePriceBand:
    """Mappa il prezzo medio a coperta sulla fascia 1–4."""
    if amount < _BAND_2_MIN:
        return VenuePriceBand.MODEST
    if amount < _BAND_3_MIN:
        return VenuePriceBand.MODERATE
    if amount < _BAND_4_MIN:
        return VenuePriceBand.EXPENSIVE
    return VenuePriceBand.VERY_EXPENSIVE


def resolved_price_band(
    menus: list[CoreVenueMenu],
    stored: VenuePriceBand | None,
) -> VenuePriceBand | None:
    """Fascia calcolata dalle carte; fallback sulla colonna ``price_band``."""
    cover = average_cover(menus)
    if cover is not None:
        return price_band_for_cover(cover)
    return stored
