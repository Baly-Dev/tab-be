"""Seed locale: Elena Ferri più il dataset di catalogo (`seed_catalog`).

Account
    email     elena.ferri@example.com
    username  elenaferri
    password  DEV_SEED_PASSWORD, oppure Tab-seed-1 se la variabile manca

La password di Elena viene riallineata a ogni esecuzione. Il profilo si compila
solo alla creazione, così un riavvio non cancella le modifiche da PATCH /me.
Il catalogo (professional, locali, gruppi) è idempotente e non tocca admin.
"""

from __future__ import annotations

import asyncio
import os
from datetime import UTC, date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth.utils.passwords import hash_password
from config.constants import Gender, VenuePriceBand
from config.db.async_session import async_session_scope, get_async_engine
from db import AppRole, AuthUser, CoreProfile, CoreUserRole, UserStatus

EMAIL = "elena.ferri@example.com"
USERNAME = "elenaferri"
DEFAULT_PASSWORD = "Tab-seed-1"
REFERRAL_CODE = "ELENAFER"


def _password() -> str | None:
    raw = os.environ.get("DEV_SEED_PASSWORD")
    if raw is None:
        return DEFAULT_PASSWORD
    value = raw.strip()
    return value or None


async def seed() -> str | None:
    """Crea o aggiorna Elena Ferri. Ritorna la password usata, oppure None se saltato."""
    password = _password()
    if password is None:
        print("seed skipped (DEV_SEED_PASSWORD empty)")
        return None

    async with async_session_scope() as session:
        user = await session.scalar(select(AuthUser).where(AuthUser.email == EMAIL))
        fresh = False
        if user is None:
            await _ensure_username_free(session)
            await _ensure_referral_free(session)
            user = AuthUser(
                email=EMAIL,
                username=USERNAME,
                referral_code=REFERRAL_CODE,
                password_hash=hash_password(password),
                status=UserStatus.ACTIVE,
                email_verified_at=datetime.now(UTC),
            )
            session.add(user)
            await session.flush()
            profile = CoreProfile(user_id=user.id, first_name="Elena", last_name="Ferri")
            session.add(profile)
            fresh = True
        else:
            user.password_hash = hash_password(password)
            user.status = UserStatus.ACTIVE
            if user.email_verified_at is None:
                user.email_verified_at = datetime.now(UTC)
            profile = await session.get(CoreProfile, user.id)
            if profile is None:
                profile = CoreProfile(user_id=user.id, first_name="Elena", last_name="Ferri")
                session.add(profile)
                fresh = True

        await _ensure_professional(session, user)
        if fresh:
            _fill_profile(profile)
    return password


async def _ensure_username_free(session: AsyncSession) -> None:
    taken = await session.scalar(select(AuthUser.id).where(AuthUser.username == USERNAME))
    if taken is not None:
        raise SystemExit(f"username {USERNAME} è già di un altro account")


async def _ensure_referral_free(session: AsyncSession) -> None:
    taken = await session.scalar(select(AuthUser.id).where(AuthUser.referral_code == REFERRAL_CODE))
    if taken is not None:
        raise SystemExit(f"referral {REFERRAL_CODE} è già di un altro account")


async def _ensure_professional(session: AsyncSession, user: AuthUser) -> None:
    role = await session.scalar(
        select(CoreUserRole.id).where(
            CoreUserRole.user_id == user.id,
            CoreUserRole.role == AppRole.PROFESSIONAL,
        )
    )
    if role is None:
        session.add(CoreUserRole(user_id=user.id, role=AppRole.PROFESSIONAL))


def _fill_profile(profile: CoreProfile) -> None:
    profile.first_name = "Elena"
    profile.last_name = "Ferri"
    profile.birth_date = date(1991, 6, 14)
    profile.gender = Gender.FEMALE.value
    profile.residence_country = "Italia"
    profile.residence_city = "Milano"
    profile.office_city = "Milano"
    profile.office_neighborhood = "Porta Nuova"
    profile.bio = "Tra Porta Nuova e Brera per pranzi curati ma puntuali con founder e advisor."
    profile.current_company_name = "Studio Ferri & Associati"
    profile.current_job_position = "Partner"
    profile.linkedin_url = "https://www.linkedin.com/in/elena-ferri-legal"
    profile.preferred_cuisine = "Pesce"
    profile.preferred_price_band = VenuePriceBand.EXPENSIVE
    profile.max_distance_meters = 1500
    profile.dietary_notes = None
    profile.prefers_meal_vouchers = True
    profile.refresh_completeness(has_interests=False)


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
    print(f"account pronto: {EMAIL}")
    print(f"password: {password}")
    if catalog:
        print("catalog seed:")
        for key, value in catalog.items():
            print(f"  {key}: {value} new")


if __name__ == "__main__":
    asyncio.run(_main())
