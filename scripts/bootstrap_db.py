"""Crea citext e le tabelle. Usato dal compose locale finché Alembic non ha revisioni."""

from __future__ import annotations

import sys
from pathlib import Path

_scripts_dir = Path(__file__).resolve().parent
_repo_root = _scripts_dir.parent
for _path in (_repo_root, _scripts_dir):
    _entry = str(_path)
    if _entry not in sys.path:
        sys.path.insert(0, _entry)

import asyncio

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from config.db.async_session import get_async_engine
from db import Base
from scripts.schema_patches import (
    patch_core_profiles,
    patch_core_tab_groups,
    patch_core_venues,
)


async def bootstrap() -> None:
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS citext"))
        await conn.run_sync(Base.metadata.create_all)
        await patch_core_venues(conn)
        await patch_core_tab_groups(conn)
        await patch_core_profiles(conn)
    async with engine.begin() as conn:
        try:
            await conn.execute(text("ALTER TYPE oauth_provider ADD VALUE IF NOT EXISTS 'apple'"))
        except ProgrammingError:
            pass
        try:
            await conn.execute(
                text("ALTER TYPE booking_status ADD VALUE IF NOT EXISTS 'no_show'")
            )
        except ProgrammingError:
            pass
        try:
            await conn.execute(
                text(
                    "UPDATE core_bookings SET status = 'confirmed' "
                    "WHERE status::text = 'requested'"
                )
            )
        except ProgrammingError:
            pass
        try:
            await conn.execute(
                text(
                    "CREATE TYPE group_visibility AS ENUM ('private', 'public')"
                ),
            )
        except ProgrammingError:
            pass
    async with engine.begin() as conn:
        try:
            await conn.execute(
                text(
                    "ALTER TABLE core_groups "
                    "ADD COLUMN IF NOT EXISTS visibility VARCHAR(16) "
                    "NOT NULL DEFAULT 'private'"
                ),
            )
        except ProgrammingError:
            pass
    await engine.dispose()
    print("schema pronto")


if __name__ == "__main__":
    asyncio.run(bootstrap())
