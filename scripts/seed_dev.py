"""Seed locale: i tre account del team TAB, più i ristoranti (`seed_catalog`).

Account (password: DEV_SEED_PASSWORD o Tab-seed-1)
    kevin.coulibaly@tabapp.net / kevincoulibaly
    francesco.placanica@tabapp.net / francescoplacanica
    filippo.lamalfa@tabapp.net / filippolamalfa

La password viene riallineata a ogni esecuzione. Il profilo si compila solo alla
creazione, così un riavvio non cancella le modifiche da PATCH /me.
Non crea prenotazioni né gruppi. Crea connessioni ``accepted`` tra Kevin e gli altri due account
del team (idempotente).
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.passwords import hash_password
from config.db.async_session import async_session_scope, get_async_engine
from config.constants import ConnectionStatus
from core.utils.connections import ensure_accepted_connection, get_connection_between
from db import AppRole, AuthUser, CoreProfile, CoreUserRole, UserStatus
from seed_identity import TAB_TEAM_ACCOUNTS

DEFAULT_PASSWORD = "Tab-seed-1"
KEVIN_EMAIL = TAB_TEAM_ACCOUNTS[0][0]
PEER_EMAILS = (TAB_TEAM_ACCOUNTS[1][0], TAB_TEAM_ACCOUNTS[2][0])


def _password() -> str | None:
    raw = os.environ.get("DEV_SEED_PASSWORD")
    if raw is None:
        return DEFAULT_PASSWORD
    value = raw.strip()
    return value or None


async def seed() -> str | None:
    """Crea o aggiorna i tre account. Ritorna la password usata, oppure None se saltato."""
    password = _password()
    if password is None:
        print("seed skipped (DEV_SEED_PASSWORD empty)")
        return None

    async with async_session_scope() as session:
        for account in TAB_TEAM_ACCOUNTS:
            await _ensure_account(session, account, password)
        await _ensure_kevin_team_connections(session)
    return password


async def _ensure_account(
    session: AsyncSession,
    account: tuple[str, str, str, str, str],
    password: str,
) -> None:
    email, username, referral, first_name, last_name = account
    user = await session.scalar(select(AuthUser).where(AuthUser.email == email))
    if user is None:
        await _ensure_username_free(session, username)
        await _ensure_referral_free(session, referral)
        user = AuthUser(
            email=email,
            username=username,
            referral_code=referral,
            password_hash=hash_password(password),
            status=UserStatus.ACTIVE,
            email_verified_at=datetime.now(UTC),
        )
        session.add(user)
        await session.flush()
        session.add(CoreProfile(user_id=user.id, first_name=first_name, last_name=last_name))
    else:
        user.password_hash = hash_password(password)
        user.status = UserStatus.ACTIVE
        if user.email_verified_at is None:
            user.email_verified_at = datetime.now(UTC)
        profile = await session.get(CoreProfile, user.id)
        if profile is None:
            session.add(CoreProfile(user_id=user.id, first_name=first_name, last_name=last_name))
        else:
            if profile.first_name is None:
                profile.first_name = first_name
            if profile.last_name is None:
                profile.last_name = last_name

    await _ensure_professional(session, user)


async def _ensure_username_free(session: AsyncSession, username: str) -> None:
    taken = await session.scalar(select(AuthUser.id).where(AuthUser.username == username))
    if taken is not None:
        raise SystemExit(f"username {username} è già di un altro account")


async def _ensure_referral_free(session: AsyncSession, referral: str) -> None:
    taken = await session.scalar(select(AuthUser.id).where(AuthUser.referral_code == referral))
    if taken is not None:
        raise SystemExit(f"referral {referral} è già di un altro account")


async def _ensure_kevin_team_connections(session: AsyncSession) -> None:
    kevin = await session.scalar(select(AuthUser).where(AuthUser.email == KEVIN_EMAIL))
    if kevin is None:
        return
    for email in PEER_EMAILS:
        peer = await session.scalar(select(AuthUser).where(AuthUser.email == email))
        if peer is None:
            continue
        before = await get_connection_between(session, kevin.id, peer.id)
        await ensure_accepted_connection(
            session,
            kevin.id,
            peer.id,
            initiated_by_id=kevin.id,
        )
        after = await get_connection_between(session, kevin.id, peer.id)
        if after is None:
            continue
        if before is None:
            print(f"connection accepted: {KEVIN_EMAIL} ↔ {email}")
        elif before.status != ConnectionStatus.ACCEPTED and after.status == ConnectionStatus.ACCEPTED:
            print(f"connection upgraded to accepted: {KEVIN_EMAIL} ↔ {email}")


async def _ensure_professional(session: AsyncSession, user: AuthUser) -> None:
    role = await session.scalar(
        select(CoreUserRole.id).where(
            CoreUserRole.user_id == user.id,
            CoreUserRole.role == AppRole.PROFESSIONAL,
        )
    )
    if role is None:
        session.add(CoreUserRole(user_id=user.id, role=AppRole.PROFESSIONAL))


async def _main() -> None:
    password: str | None = None
    catalog: dict[str, int] = {}
    try:
        password = await seed()
        import seed_catalog

        async with async_session_scope() as session:
            catalog = await seed_catalog.seed(session)
    finally:
        await get_async_engine().dispose()
    if password is None:
        return
    print("account pronti:")
    for email, username, _, first, last in TAB_TEAM_ACCOUNTS:
        print(f"  {email} ({username}) — {first} {last}")
    print(f"password: {password}")
    if catalog:
        print("catalog seed:")
        for key, value in catalog.items():
            print(f"  {key}: {value} new")


if __name__ == "__main__":
    asyncio.run(_main())
