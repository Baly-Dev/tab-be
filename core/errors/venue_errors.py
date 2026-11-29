"""Errori HTTP per i ristoranti abituali."""

from __future__ import annotations

from fastapi import HTTPException, status


def http_error_venue_not_found() -> HTTPException:
    """404 quando il locale non esiste o non è pubblicato."""
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail={
            "code": "venue_not_found",
            "message": "Restaurant not found",
        },
    )
