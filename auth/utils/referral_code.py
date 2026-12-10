"""Codici invito piattaforma: random, mai derivati da nome o username."""

from __future__ import annotations

import secrets
import string
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

_ALPHABET = string.ascii_uppercase + string.digits
REFERRAL_CODE_LENGTH = 10
_MAX_ATTEMPTS = 50


def generate_referral_code() -> str:
    """Singolo codice candidato (10 caratteri A-Z0-9)."""
    return "".join(secrets.choice(_ALPHABET) for _ in range(REFERRAL_CODE_LENGTH))


async def generate_unique_referral_code(
    db: AsyncSession,
    *,
    exclude_user_id: uuid.UUID | None = None,
) -> str:
    """Codice non presente in ``auth_users.referral_code``."""
    from auth.models.user import AuthUser

    for _ in range(_MAX_ATTEMPTS):
        candidate = generate_referral_code()
        stmt = select(AuthUser.id).where(AuthUser.referral_code == candidate)
        if exclude_user_id is not None:
            stmt = stmt.where(AuthUser.id != exclude_user_id)
        if await db.scalar(stmt) is None:
            return candidate
    raise RuntimeError("Unable to generate unique referral code")