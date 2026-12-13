"""Azzera il database locale e ricrea lo schema vuoto.

Cancella lo schema ``public`` (tabelle, enum, dati) e rilancia ``bootstrap_db``.
Non tocca Redis.

    python scripts/reset_db.py --yes
    python scripts/reset_db.py --yes --seed
"""

from __future__ import annotations

import sys
from pathlib import Path

_scripts_dir = Path(__file__).resolve().parent
_repo_root = _scripts_dir.parent
for _path in (_repo_root, _scripts_dir):
    _entry = str(_path)
    if _entry not in sys.path:
        sys.path.insert(0, _entry)


import argparse
import asyncio

from sqlalchemy import text

from bootstrap_db import bootstrap
from config import get_settings
from config.db.async_session import async_session_scope, get_async_engine, get_async_sessionmaker


def _recycle_engine() -> None:
    """Il engine è in cache: dopo ``dispose`` va invalidata, altrimenti resta chiuso."""
    get_async_engine.cache_clear()
    get_async_sessionmaker.cache_clear()


async def reset(*, seed: bool) -> None:
    settings = get_settings()
    print(f"azzero {settings.db_name} su {settings.db_host}:{settings.db_port}")
    engine = get_async_engine()
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO public"))
        await conn.execute(text("GRANT ALL ON SCHEMA public TO CURRENT_USER"))
    await engine.dispose()
    _recycle_engine()

    await bootstrap()
    _recycle_engine()

    if not seed:
        print("database vuoto")
        return

    import seed_catalog
    import seed_dev
    import seed_identity

    password = await seed_dev.seed()
    async with async_session_scope() as session:
        catalog = await seed_catalog.seed(session)
    await get_async_engine().dispose()
    if password is None:
        print("schema pronto, seed saltato (DEV_SEED_PASSWORD empty)")
        return
    print("account pronti:")
    for account in seed_dev.TAB_TEAM_ACCOUNTS + seed_identity.TAB_DEMO_ACCOUNTS:
        email, username, _, first, last = account[:5]
        print(f"  {email} ({username}) — {first} {last}")
    print(f"password: {password}")
    for key, value in catalog.items():
        print(f"  {key}: {value} new")


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Azzera il database di tab-be e ricrea lo schema.")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Conferma la cancellazione di tutti i dati.",
    )
    parser.add_argument(
        "--seed",
        action="store_true",
        help="Dopo il reset riesegue seed_dev (15 utenti, connessioni, 100 ristoranti).",
    )
    return parser.parse_args()


def main() -> None:
    args = _args()
    if not args.yes:
        raise SystemExit("manca --yes: il reset cancella tutti i dati del database")
    asyncio.run(reset(seed=args.seed))


if __name__ == "__main__":
    main()
