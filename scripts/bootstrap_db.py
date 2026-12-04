"""Crea citext e le tabelle. Usato dal compose locale finché Alembic non ha revisioni."""

from __future__ import annotations

import asyncio

from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from config.db.async_session import get_async_engine
from db import Base


async def bootstrap() -> None:
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS citext"))
        await conn.run_sync(Base.metadata.create_all)
    async with engine.begin() as conn:
        try:
            await conn.execute(text("ALTER TYPE oauth_provider ADD VALUE IF NOT EXISTS 'apple'"))
        except ProgrammingError:
            pass
    await engine.dispose()
    print("schema pronto")


if __name__ == "__main__":
    asyncio.run(bootstrap())
