"""Patch SQL per DB già creati: ``create_all`` non aggiunge colonne nuove."""

from __future__ import annotations

import enum

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from config.constants import (
    SubscriptionStatus,
    VenueCuisineKind,
    VenuePriceBand,
    VenueStatus,
)


def _enum_literals(enum_cls: type[enum.Enum]) -> str:
    return ", ".join(f"'{member.value}'" for member in enum_cls)


async def _ensure_enum(conn: AsyncConnection, type_name: str, enum_cls: type[enum.Enum]) -> None:
    values = _enum_literals(enum_cls)
    await conn.execute(
        text(
            f"""
            DO $$ BEGIN
              CREATE TYPE {type_name} AS ENUM ({values});
            EXCEPTION
              WHEN duplicate_object THEN NULL;
            END $$;
            """
        )
    )


async def patch_core_profiles(conn: AsyncConnection) -> None:
    """Aggiunge preferenze email e push sui profili già creati."""
    table = await conn.scalar(text("SELECT to_regclass('public.core_profiles')"))
    if table is None:
        return
    await conn.execute(
        text(
            "ALTER TABLE core_profiles "
            "ADD COLUMN IF NOT EXISTS email_notifications_enabled "
            "BOOLEAN NOT NULL DEFAULT true"
        ),
    )
    await conn.execute(
        text(
            "ALTER TABLE core_profiles "
            "ADD COLUMN IF NOT EXISTS push_notifications_enabled "
            "BOOLEAN NOT NULL DEFAULT true"
        ),
    )
    await conn.execute(
        text(
            "ALTER TABLE core_profiles "
            "ADD COLUMN IF NOT EXISTS email_alert_prefs "
            "JSONB NOT NULL DEFAULT '{}'::jsonb"
        ),
    )
    await conn.execute(
        text(
            "ALTER TABLE core_profiles "
            "ADD COLUMN IF NOT EXISTS push_alert_prefs "
            "JSONB NOT NULL DEFAULT '{}'::jsonb"
        ),
    )


async def patch_core_tab_groups(conn: AsyncConnection) -> None:
    """Aggiunge ``share_code`` sui TAB Group già creati."""
    table = await conn.scalar(text("SELECT to_regclass('public.core_tab_groups')"))
    if table is None:
        return
    await conn.execute(
        text("ALTER TABLE core_tab_groups ADD COLUMN IF NOT EXISTS share_code TEXT"),
    )
    await conn.execute(
        text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_core_tab_groups_share_code "
            "ON core_tab_groups (share_code) WHERE share_code IS NOT NULL"
        ),
    )


async def patch_core_venues(conn: AsyncConnection) -> None:
    """Allinea ``core_venues`` al modello [CoreVenue] corrente."""
    table = await conn.scalar(text("SELECT to_regclass('public.core_venues')"))
    if table is None:
        return

    await _ensure_enum(conn, "venue_cuisine_kind", VenueCuisineKind)
    await _ensure_enum(conn, "venue_price_band", VenuePriceBand)
    await _ensure_enum(conn, "venue_status", VenueStatus)
    await _ensure_enum(conn, "subscription_status", SubscriptionStatus)

    for statement in _CORE_VENUES_ALTER_STATEMENTS:
        await conn.execute(text(statement))


_CORE_VENUES_ALTER_STATEMENTS: tuple[str, ...] = (
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS summary TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS description TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS primary_cuisine TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS cuisine_kind venue_cuisine_kind",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS price_band venue_price_band",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS phone TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS website TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS email TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS address_line TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS neighborhood TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS city TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS postal_code TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS country TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS latitude NUMERIC(9, 6)",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS longitude NUMERIC(9, 6)",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS timezone TEXT NOT NULL DEFAULT 'Europe/Rome'",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS dress_code TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS cover_url TEXT",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS accepts_meal_vouchers BOOLEAN NOT NULL DEFAULT false",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS commission_rate NUMERIC(5, 4) NOT NULL DEFAULT 0.1500",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS subscription_status subscription_status NOT NULL DEFAULT 'inactive'",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS subscription_amount NUMERIC(10, 2)",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS subscription_started_at TIMESTAMPTZ",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS status venue_status NOT NULL DEFAULT 'draft'",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ NOT NULL DEFAULT now()",
    "ALTER TABLE core_venues ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ NOT NULL DEFAULT now()",
)