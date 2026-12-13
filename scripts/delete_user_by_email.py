"""Elimina un utente (e relazioni CASCADE) a partire dall'email.

Rimuove avatar in storage, social account, refresh token e la riga ``auth_users``.
Profilo, connessioni, prenotazioni, gruppi, notifiche, ecc. seguono le FK CASCADE.

    python scripts/delete_user_by_email.py user@example.com --yes
    python scripts/delete_user_by_email.py user@example.com --yes --force-super-admin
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
import re
import uuid

from sqlalchemy import func, select

from auth.models.user import AuthUser
from auth.utils.account_purge import AccountPurgeError, purge_auth_user
from config.constants import AppRole, UserStatus
from config.db.async_session import async_session_scope, get_async_engine
from core.models.user_role import CoreUserRole
from core.utils.roles import load_user_roles
from services.redis import get_async_redis_service


def _normalize_email(raw: str) -> str:
    email = raw.strip().lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise SystemExit(f"email non valida: {raw!r}")
    return email


async def _reject_last_super_admin(session, user_id: uuid.UUID) -> None:
    if AppRole.SUPER_ADMIN.value not in await load_user_roles(session, user_id):
        return
    others = await session.scalar(
        select(func.count())
        .select_from(CoreUserRole)
        .join(AuthUser, AuthUser.id == CoreUserRole.user_id)
        .where(
            CoreUserRole.role == AppRole.SUPER_ADMIN,
            AuthUser.status == UserStatus.ACTIVE,
            CoreUserRole.user_id != user_id,
        )
    )
    if int(others or 0) == 0:
        raise SystemExit(
            "rifiutato: è l'unico super admin attivo. "
            "Usa --force-super-admin solo se sei sicuro."
        )


async def delete_by_email(
    email: str,
    *,
    force_super_admin: bool,
) -> uuid.UUID:
    email_norm = _normalize_email(email)
    redis = get_async_redis_service()
    if redis.is_configured:
        await redis.connect()
    try:
        async with async_session_scope() as session:
            user = await session.scalar(select(AuthUser).where(AuthUser.email == email_norm))
            if user is None:
                raise SystemExit(f"nessun utente con email {email_norm}")

            print(
                f"elimino {email_norm} "
                f"(id={user.id}, username={user.username}, status={user.status.value})"
            )
            if not force_super_admin:
                await _reject_last_super_admin(session, user.id)

            try:
                await purge_auth_user(session, user)
            except AccountPurgeError as exc:
                raise SystemExit(exc.message) from exc

            return user.id
    finally:
        if redis.is_configured:
            await redis.close()
        await get_async_engine().dispose()


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Cancella un utente tab-be e i dati collegati (CASCADE), dato l'email.",
    )
    parser.add_argument("email", help="Email dell'account da eliminare")
    parser.add_argument(
        "--yes",
        action="store_true",
        help="Conferma la cancellazione permanente.",
    )
    parser.add_argument(
        "--force-super-admin",
        action="store_true",
        help="Consenti di eliminare l'ultimo super admin attivo.",
    )
    return parser.parse_args()


def main() -> None:
    args = _args()
    if not args.yes:
        raise SystemExit("manca --yes: la cancellazione è permanente e non recuperabile")
    user_id = asyncio.run(
        delete_by_email(args.email, force_super_admin=args.force_super_admin)
    )
    print(f"utente eliminato: {user_id}")


if __name__ == "__main__":
    main()