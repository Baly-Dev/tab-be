from decimal import Decimal

from config.constants import VenuePriceBand
from core.utils.venue_price import price_band_for_cover


def test_thefork_euro_bands() -> None:
    assert price_band_for_cover(Decimal("19.00")) is VenuePriceBand.MODEST
    assert price_band_for_cover(Decimal("20.00")) is VenuePriceBand.MODERATE
    assert price_band_for_cover(Decimal("35.00")) is VenuePriceBand.MODERATE
    assert price_band_for_cover(Decimal("40.00")) is VenuePriceBand.EXPENSIVE
    assert price_band_for_cover(Decimal("60.00")) is VenuePriceBand.VERY_EXPENSIVE
