"""Crea citext e le tabelle. Usato dal compose locale finché Alembic non ha revisioni."""

from __future__ import annotations

import asyncio

from sqlalchemy import text

from config.db.async_session import get_async_engine
from db import Base


async def bootstrap() -> None:
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS citext"))
        await conn.run_sync(Base.metadata.create_all)
    await engine.dispose()
    print("schema pronto")


if __name__ == "__main__":
    asyncio.run(bootstrap())
