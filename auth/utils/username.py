"""Generazione username univoco da nome e cognome. Mai dall'email."""

from __future__ import annotations

import random
import re
import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser

_USERNAME_RE = re.compile(r"^[a-z0-9_]{3,32}$")
_MAX_ATTEMPTS = 50


def _normalize_name_part(s: str) -> str:
    """Lowercase, solo [a-z], strip."""
    return re.sub(r"[^a-z]", "", s.strip().lower())


def username_base(*, first_name: str | None = None, last_name: str | None = None) -> str:
    """Radice ``nome_cognome`` (o ``user``). Non accetta e non usa l'email."""
    first = _normalize_name_part(first_name or "")
    last = _normalize_name_part(last_name or "")

    if first and last:
        base = f"{first}_{last}"[:27]
    elif first or last:
        base = (first or last)[:27]
    else:
        base = "user"

    if len(base) < 3:
        base = f"user_{base}"[:27]
    if len(base) < 3:
        base = "usr"
    return base


async def generate_unique_username(
    db: AsyncSession,
    *,
    first_name: str | None = None,
    last_name: str | None = None,
    exclude_user_id: uuid.UUID | None = None,
) -> str:
    """Genera ``nome_cognome_NNNN``. Mai derivato dall'email."""
    base = username_base(first_name=first_name, last_name=last_name)

    async def _free(candidate: str) -> bool:
        if not _USERNAME_RE.fullmatch(candidate):
            return False
        stmt = select(AuthUser.id).where(AuthUser.username == candidate)
        if exclude_user_id is not None:
            stmt = stmt.where(AuthUser.id != exclude_user_id)
        return await db.scalar(stmt) is None

    for _ in range(_MAX_ATTEMPTS):
        candidate = f"{base}_{random.randint(1000, 9999)}"
        if await _free(candidate):
            return candidate

    for _ in range(_MAX_ATTEMPTS):
        candidate = f"{base}_{random.randint(100000, 999999)}"[:32]
        if await _free(candidate):
            return candidate

    raise RuntimeError(f"Unable to generate unique username for base '{base}'")