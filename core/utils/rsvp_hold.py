"""Hold RSVP sul TAB e cutoff verso il locale."""

from __future__ import annotations

from datetime import datetime, timedelta

RSVP_HOLD_MINUTES = 30
VENUE_CUTOFF_MINUTES = 10


def venue_cutoff_at(scheduled_at: datetime) -> datetime:
    """Ultimo istante in cui il tavolo può partire verso il locale."""
    return scheduled_at - timedelta(minutes=VENUE_CUTOFF_MINUTES)


def rsvp_deadline_for(scheduled_at: datetime, now: datetime) -> datetime | None:
    """Fine hold: 30 minuti, o il cutoff ristorante se arriva prima.

    ``None`` se siamo già dentro i 10 minuti: lo slot non è più prenotabile.
    """
    cutoff = venue_cutoff_at(scheduled_at)
    if now >= cutoff:
        return None
    hold_end = now + timedelta(minutes=RSVP_HOLD_MINUTES)
    return hold_end if hold_end < cutoff else cutoff
