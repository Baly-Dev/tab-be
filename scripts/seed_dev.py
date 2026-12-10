"""Seed locale: account team TAB + persone demo, ristoranti (`seed_catalog`), connessioni.

Account (password: DEV_SEED_PASSWORD o Tab-seed-1)
    kevin.coulibaly@tabapp.net / kevincoulibaly
    francesco.placanica@tabapp.net / francescoplacanica
    filippo.lamalfa@tabapp.net / filippolamalfa
    + 12 profili demo @tabapp.net (vedi seed_identity.TAB_DEMO_ACCOUNTS)

La password viene riallineata a ogni esecuzione. Il profilo si compila solo alla
creazione, così un riavvio non cancella le modifiche da PATCH /me.
Non crea prenotazioni né gruppi.

Connessioni (idempotenti; non inviano notifiche):
    - ``accepted`` tra Kevin, il team, alcuni demo e piccoli cluster (2° grado)
    - ``pending`` in arrivo / inviate / tra demo per testare Rete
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

import asyncio
import os
import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.passwords import hash_password
from auth.utils.referral_code import generate_unique_referral_code
from config.db.async_session import async_session_scope, get_async_engine
from config.constants import ConnectionStatus
from core.utils.connections import (
    ensure_accepted_connection,
    ensure_pending_connection,
    get_connection_between,
)
from db import AppRole, AuthUser, CoreProfile, CoreUserRole, UserStatus
from seed_identity import (
    LEGACY_SEED_REFERRAL_CODES,
    TAB_DEMO_ACCOUNTS,
    TAB_TEAM_ACCOUNTS,
)

DEFAULT_PASSWORD = "Tab-seed-1"
KEVIN_EMAIL = TAB_TEAM_ACCOUNTS[0][0]
FRANCESCO_EMAIL = TAB_TEAM_ACCOUNTS[1][0]
FILIPPO_EMAIL = TAB_TEAM_ACCOUNTS[2][0]

# (email_a, email_b, initiator_email) — grafo accepted
SEED_ACCEPTED_CONNECTIONS: tuple[tuple[str, str, str], ...] = (
    # Team (Kevin hub)
    (KEVIN_EMAIL, FRANCESCO_EMAIL, KEVIN_EMAIL),
    (KEVIN_EMAIL, FILIPPO_EMAIL, KEVIN_EMAIL),
    (KEVIN_EMAIL, "sofia.rossi@tabapp.net", KEVIN_EMAIL),
    (KEVIN_EMAIL, "marco.ferrari@tabapp.net", "marco.ferrari@tabapp.net"),
    (KEVIN_EMAIL, "elena.romano@tabapp.net", KEVIN_EMAIL),
    # Francesco — vicini per discover sul suo profilo
    (FRANCESCO_EMAIL, "sofia.rossi@tabapp.net", FRANCESCO_EMAIL),
    (FRANCESCO_EMAIL, "giulia.conti@tabapp.net", "giulia.conti@tabapp.net"),
    (FRANCESCO_EMAIL, "luca.bianchi@tabapp.net", FRANCESCO_EMAIL),
    # Filippo — altro cluster
    (FILIPPO_EMAIL, "marco.ferrari@tabapp.net", FILIPPO_EMAIL),
    (FILIPPO_EMAIL, "andrea.galli@tabapp.net", "andrea.galli@tabapp.net"),
    (FILIPPO_EMAIL, "chiara.esposito@tabapp.net", FILIPPO_EMAIL),
    # Cluster demo (2° grado da Kevin)
    ("sofia.rossi@tabapp.net", "giulia.conti@tabapp.net", "sofia.rossi@tabapp.net"),
    ("sofia.rossi@tabapp.net", "luca.bianchi@tabapp.net", "luca.bianchi@tabapp.net"),
    ("marco.ferrari@tabapp.net", "andrea.galli@tabapp.net", "marco.ferrari@tabapp.net"),
    ("matteo.costa@tabapp.net", "davide.lombardi@tabapp.net", "matteo.costa@tabapp.net"),
    ("matteo.costa@tabapp.net", "valentina.fontana@tabapp.net", "valentina.fontana@tabapp.net"),
    ("davide.lombardi@tabapp.net", "federica.ricci@tabapp.net", "davide.lombardi@tabapp.net"),
    ("davide.lombardi@tabapp.net", "simone.moretti@tabapp.net", "simone.moretti@tabapp.net"),
    ("federica.ricci@tabapp.net", "valentina.fontana@tabapp.net", "federica.ricci@tabapp.net"),
)

# (initiator_email, target_email) — richieste pending
SEED_PENDING_CONNECTIONS: tuple[tuple[str, str], ...] = (
    # In arrivo a Kevin
    ("chiara.esposito@tabapp.net", KEVIN_EMAIL),
    ("valentina.fontana@tabapp.net", KEVIN_EMAIL),
    ("simone.moretti@tabapp.net", KEVIN_EMAIL),
    # Inviate da Kevin
    (KEVIN_EMAIL, "giulia.conti@tabapp.net"),
    (KEVIN_EMAIL, "federica.ricci@tabapp.net"),
    # Tra demo
    ("andrea.galli@tabapp.net", "matteo.costa@tabapp.net"),
    ("elena.romano@tabapp.net", "davide.lombardi@tabapp.net"),
    (FRANCESCO_EMAIL, "matteo.costa@tabapp.net"),
)


def _password() -> str | None:
    raw = os.environ.get("DEV_SEED_PASSWORD")
    if raw is None:
        return DEFAULT_PASSWORD
    value = raw.strip()
    return value or None


def _all_accounts() -> tuple[tuple[str, ...], ...]:
    return TAB_TEAM_ACCOUNTS + TAB_DEMO_ACCOUNTS


async def seed() -> str | None:
    """Crea o aggiorna gli account e le connessioni seed. Ritorna la password usata."""
    password = _password()
    if password is None:
        print("seed skipped (DEV_SEED_PASSWORD empty)")
        return None

    async with async_session_scope() as session:
        for account in _all_accounts():
            await _ensure_account(session, account, password)
        counts = await _ensure_seed_connections(session)
        print(
            "connections seed:"
            f" {counts['accepted_new']} accepted new,"
            f" {counts['accepted_upgraded']} upgraded,"
            f" {counts['pending_new']} pending new"
        )
    return password


async def _ensure_account(
    session: AsyncSession,
    account: tuple[str, ...],
    password: str,
) -> None:
    email, username, first_name, last_name = account[:4]
    company = account[4] if len(account) > 4 else None
    job = account[5] if len(account) > 5 else None
    city = account[6] if len(account) > 6 else None

    user = await session.scalar(select(AuthUser).where(AuthUser.email == email))
    if user is None:
        await _ensure_username_free(session, username)
        referral = await generate_unique_referral_code(session)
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
        profile = CoreProfile(user_id=user.id, first_name=first_name, last_name=last_name)
        _apply_demo_profile_fields(profile, company=company, job=job, city=city)
        session.add(profile)
    else:
        user.password_hash = hash_password(password)
        user.status = UserStatus.ACTIVE
        if user.referral_code in LEGACY_SEED_REFERRAL_CODES:
            user.referral_code = await generate_unique_referral_code(
                session,
                exclude_user_id=user.id,
            )
        if user.email_verified_at is None:
            user.email_verified_at = datetime.now(UTC)
        profile = await session.get(CoreProfile, user.id)
        if profile is None:
            profile = CoreProfile(user_id=user.id, first_name=first_name, last_name=last_name)
            _apply_demo_profile_fields(profile, company=company, job=job, city=city)
            session.add(profile)
        else:
            if profile.first_name is None:
                profile.first_name = first_name
            if profile.last_name is None:
                profile.last_name = last_name

    await _ensure_professional(session, user)


def _apply_demo_profile_fields(
    profile: CoreProfile,
    *,
    company: str | None,
    job: str | None,
    city: str | None,
) -> None:
    if company:
        profile.current_company_name = company
    if job:
        profile.current_job_position = job
    if city:
        profile.residence_city = city
        profile.office_city = city


async def _ensure_username_free(session: AsyncSession, username: str) -> None:
    taken = await session.scalar(select(AuthUser.id).where(AuthUser.username == username))
    if taken is not None:
        raise SystemExit(f"username {username} è già di un altro account")


async def _lookup_user_id(session: AsyncSession, email: str) -> uuid.UUID | None:
    user = await session.scalar(select(AuthUser).where(AuthUser.email == email))
    if user is None:
        print(f"connections seed warning: account assente ({email})")
        return None
    return user.id


async def _ensure_seed_connections(session: AsyncSession) -> dict[str, int]:
    accepted_new = 0
    accepted_upgraded = 0
    pending_new = 0

    for email_a, email_b, initiator_email in SEED_ACCEPTED_CONNECTIONS:
        id_a = await _lookup_user_id(session, email_a)
        id_b = await _lookup_user_id(session, email_b)
        id_initiator = await _lookup_user_id(session, initiator_email)
        if id_a is None or id_b is None or id_initiator is None:
            continue
        before = await get_connection_between(session, id_a, id_b)
        await ensure_accepted_connection(
            session,
            id_a,
            id_b,
            initiated_by_id=id_initiator,
        )
        after = await get_connection_between(session, id_a, id_b)
        if after is None:
            continue
        if before is None:
            accepted_new += 1
        elif before.status != ConnectionStatus.ACCEPTED and after.status == ConnectionStatus.ACCEPTED:
            accepted_upgraded += 1

    for initiator_email, target_email in SEED_PENDING_CONNECTIONS:
        id_initiator = await _lookup_user_id(session, initiator_email)
        id_target = await _lookup_user_id(session, target_email)
        if id_initiator is None or id_target is None:
            continue
        before = await get_connection_between(session, id_initiator, id_target)
        if before is not None:
            continue
        await ensure_pending_connection(
            session,
            id_initiator,
            id_target,
            initiated_by_id=id_initiator,
        )
        pending_new += 1

    return {
        "accepted_new": accepted_new,
        "accepted_upgraded": accepted_upgraded,
        "pending_new": pending_new,
    }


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
    for account in _all_accounts():
        email, username, _, first, last = account[:5]
        print(f"  {email} ({username}) — {first} {last}")
    print(f"password: {password}")
    if catalog:
        print("catalog seed:")
        for key, value in catalog.items():
            print(f"  {key}: {value} new")


if __name__ == "__main__":
    asyncio.run(_main())