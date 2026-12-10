"""Dataset di prova: solo ristoranti.

Cinque locali con gli id dell'app nativa, più locali generati, per un totale di
100. Idempotente: inserisce solo gli slug mancanti. Non crea utenti, prenotazioni
né gruppi. Se i tre account del team esistono già, li ruota come owner.
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.user import AuthUser
from config.constants import (
    SubscriptionStatus,
    VenueCuisineKind,
    VenueMenuKind,
    VenueStaffRole,
    VenueStatus,
)
from config.db.async_session import async_session_scope, get_async_engine
from core.models.availability import CoreVenueShift, CoreVenueShiftOverride
from core.models.menu import CoreVenueMenu, CoreVenueMenuImage, CoreVenueMenuWindow
from core.models.venue import CoreVenue, CoreVenueImage, CoreVenueMembership
from core.utils.venue_price import price_band_for_cover
from seed_identity import TAB_TEAM_ACCOUNTS

ROME = ZoneInfo("Europe/Rome")
TARGET_VENUE_COUNT = 100
DEFAULT_PASSWORD = "Tab-seed-1"

LAST_NAMES = (
    "Bianchi",
    "Colombo",
    "Ricci",
    "Galli",
    "Ferrari",
    "Conti",
    "Esposito",
    "Romano",
    "Greco",
    "Costa",
    "Fontana",
    "Moretti",
    "Barbieri",
    "Lombardi",
    "Giordano",
    "Rinaldi",
    "Caruso",
    "Ferrara",
    "Marchetti",
    "Testa",
    "Gatti",
    "Longo",
    "Leone",
    "Mancini",
    "Vitale",
    "Sanna",
    "De Luca",
    "Pellegrini",
)
NEIGHBORHOODS = (
    ("Porta Nuova", Decimal("45.485200"), Decimal("9.189800")),
    ("Isola", Decimal("45.487100"), Decimal("9.188200")),
    ("Brera", Decimal("45.471900"), Decimal("9.187600")),
    ("CityLife", Decimal("45.478000"), Decimal("9.156400")),
    ("Monumentale", Decimal("45.485800"), Decimal("9.179400")),
    ("Porta Romana", Decimal("45.452200"), Decimal("9.202800")),
    ("Navigli", Decimal("45.451400"), Decimal("9.175200")),
    ("Porta Venezia", Decimal("45.475600"), Decimal("9.205400")),
    ("Garibaldi", Decimal("45.481400"), Decimal("9.187000")),
    ("Cinque Vie", Decimal("45.463200"), Decimal("9.186400")),
    ("Lambrate", Decimal("45.484600"), Decimal("9.237200")),
    ("Ticinese", Decimal("45.455800"), Decimal("9.181200")),
)
CUISINES: tuple[tuple[VenueCuisineKind, str, str], ...] = (
    (VenueCuisineKind.ITALIAN, "Italiana", "Trattoria"),
    (VenueCuisineKind.MILANESE, "Milanese", "Osteria"),
    (VenueCuisineKind.SEAFOOD, "Pesce", "Pescheria"),
    (VenueCuisineKind.BOWL, "Bowl", "Tavola"),
    (VenueCuisineKind.CONTEMPORARY, "Contemporanea", "Bistrot"),
    (VenueCuisineKind.PIZZA, "Pizza", "Pizzeria"),
    (VenueCuisineKind.MEAT, "Di carne", "Braceria"),
    (VenueCuisineKind.VEGETARIAN, "Vegetariana", "Cucina"),
    (VenueCuisineKind.MEDITERRANEAN, "Mediterranea", "Taverna"),
    (VenueCuisineKind.ASIAN, "Asiatica", "Casa"),
)
COVER_PRICES = (
    Decimal("16.00"),
    Decimal("18.50"),
    Decimal("22.00"),
    Decimal("24.00"),
    Decimal("28.00"),
    Decimal("32.00"),
    Decimal("38.00"),
    Decimal("42.00"),
    Decimal("48.00"),
    Decimal("55.00"),
    Decimal("62.00"),
    Decimal("78.00"),
)
DRESS = (
    "Tavolo tranquillo",
    "Tavoli distanziati",
    None,
    "Smart casual",
    "Tavolo riservato",
)


def _password() -> str | None:
    raw = os.environ.get("DEV_SEED_PASSWORD")
    if raw is None:
        return DEFAULT_PASSWORD
    value = raw.strip()
    return value or None


def _photo(kind: str, key: str) -> str:
    return f"https://picsum.photos/seed/tab-{kind}-{key}/960/640"


async def _ensure_schema(session: AsyncSession) -> None:
    """Aggiunge ``cuisine_kind`` sui DB creati prima della colonna (create_all non altera)."""
    values = ", ".join(f"'{kind.value}'" for kind in VenueCuisineKind)
    await session.execute(
        text(
            f"""
            DO $$ BEGIN
              CREATE TYPE venue_cuisine_kind AS ENUM ({values});
            EXCEPTION
              WHEN duplicate_object THEN NULL;
            END $$;
            """
        )
    )
    await session.execute(
        text(
            """
            ALTER TABLE core_venues
            ADD COLUMN IF NOT EXISTS cuisine_kind venue_cuisine_kind
            """
        )
    )


# Same ids/slugs as tab-fe-native `demo_venues.dart`, so the list bookmark
# can POST `/me/usual-venues` against a seeded local API.
_NATIVE_CATALOG = (
    (
        "6f1c2a10-1111-4111-8111-000000000001",
        "casa-ada",
        "Casa Ada",
        "Porta Nuova",
        Decimal("45.486374"),
        Decimal("9.189763"),
        Decimal("24.00"),
        VenueCuisineKind.ITALIAN,
        "Italiana",
        True,
    ),
    (
        "6f1c2a10-1111-4111-8111-000000000002",
        "ratana",
        "Ratanà Bistrot",
        "Isola",
        Decimal("45.487200"),
        Decimal("9.188100"),
        Decimal("30.00"),
        VenueCuisineKind.ITALIAN,
        "Italiana",
        False,
    ),
    (
        "6f1c2a10-1111-4111-8111-000000000003",
        "solferino",
        "Osteria Solferino",
        "Brera",
        Decimal("45.475800"),
        Decimal("9.188900"),
        Decimal("28.00"),
        VenueCuisineKind.ITALIAN,
        "Italiana",
        True,
    ),
    (
        "6f1c2a10-1111-4111-8111-000000000004",
        "latteria-12",
        "Latteria 12",
        "CityLife",
        Decimal("45.481900"),
        Decimal("9.156400"),
        Decimal("19.00"),
        VenueCuisineKind.ITALIAN,
        "Italiana",
        True,
    ),
    (
        "6f1c2a10-1111-4111-8111-000000000005",
        "ceresio",
        "Ceresio Terrazza",
        "Monumentale",
        Decimal("45.491100"),
        Decimal("9.182200"),
        Decimal("35.00"),
        VenueCuisineKind.ITALIAN,
        "Italiana",
        False,
    ),
)


async def seed(session: AsyncSession) -> dict[str, int]:
    """Inserisce i ristoranti mancanti fino a 100. Ritorna i conteggi creati."""
    if _password() is None:
        print("catalog seed skipped (DEV_SEED_PASSWORD empty)")
        return {}

    counts = {"venues": 0}
    now = datetime.now(ROME)
    await _ensure_schema(session)
    owners = await _team_owners(session)
    await _ensure_native_catalog_venues(session, owners, counts)
    generated_count = TARGET_VENUE_COUNT - len(_NATIVE_CATALOG)
    await _ensure_venues(session, owners, now, generated_count, counts)
    return counts


def _lunch_window_band(index: int) -> tuple[time, time]:
    """Most venues 12:45–14:30; mix of early starts and late service past 14:30."""
    band = index % 20
    if band < 12:
        return time(12, 45), time(14, 30)
    if band == 12:
        return time(12, 30), time(14, 30)
    if band == 13:
        return time(13, 0), time(14, 30)
    if band == 14:
        return time(12, 0), time(14, 30)
    if band == 15:
        return time(12, 15), time(14, 30)
    if band == 16:
        return time(12, 45), time(15, 0)
    if band == 17:
        return time(12, 45), time(15, 30)
    if band == 18:
        return time(13, 0), time(16, 0)
    return time(12, 45), time(16, 0)


async def _team_owners(session: AsyncSession) -> list[AuthUser]:
    owners: list[AuthUser] = []
    for email, *_rest in TAB_TEAM_ACCOUNTS:
        user = await session.scalar(select(AuthUser).where(AuthUser.email == email))
        if user is not None:
            owners.append(user)
    return owners


async def _ensure_native_catalog_venues(
    session: AsyncSession,
    owners: list[AuthUser],
    counts: dict[str, int],
) -> list[CoreVenue]:
    """Locali dell'elenco nativo. Id fissi, così il preferito non fa 404."""
    venues: list[CoreVenue] = []
    for index, row in enumerate(_NATIVE_CATALOG):
        venue_id, slug, name, neighborhood, lat, lng, cover, kind, label, vouchers = row
        venue = await session.scalar(select(CoreVenue).where(CoreVenue.slug == slug))
        if venue is None:
            venue = await session.get(CoreVenue, uuid.UUID(venue_id))
        if venue is None:
            venue = CoreVenue(
                id=uuid.UUID(venue_id),
                name=name,
                slug=slug,
                summary=f"Formula pranzo a {neighborhood}.",
                description=f"{name} a {neighborhood}.",
                primary_cuisine=label,
                cuisine_kind=kind,
                price_band=price_band_for_cover(cover),
                address_line="",
                neighborhood=neighborhood,
                city="Milano",
                country="IT",
                latitude=lat,
                longitude=lng,
                timezone="Europe/Rome",
                cover_url=_photo("cover", slug),
                accepts_meal_vouchers=vouchers,
                status=VenueStatus.PUBLISHED,
            )
            session.add(venue)
            await session.flush()
            await _ensure_owner(session, venue, owners, index)
            lunch = CoreVenueMenu(
                venue_id=venue.id,
                name="Pranzo di oggi",
                includes="Pane, acqua e caffè.",
                price_amount=cover,
                currency="EUR",
                kind=VenueMenuKind.LUNCH,
                sort_order=0,
                is_published=True,
            )
            session.add(lunch)
            await session.flush()
            lunch_start, lunch_end = _lunch_window_band(index)
            for weekday in range(1, 7):
                session.add(
                    CoreVenueMenuWindow(
                        menu_id=lunch.id,
                        weekday=weekday,
                        starts_at=lunch_start,
                        ends_at=lunch_end,
                    )
                )
            counts["venues"] += 1
        venues.append(venue)
    return venues


async def _ensure_venues(
    session: AsyncSession,
    owners: list[AuthUser],
    now: datetime,
    count: int,
    counts: dict[str, int],
) -> list[CoreVenue]:
    venues: list[CoreVenue] = []
    for idx in range(count):
        slug = f"seed-locale-{idx:02d}"
        venue = await session.scalar(select(CoreVenue).where(CoreVenue.slug == slug))
        cuisine_kind, cuisine_label, prefix = CUISINES[idx % len(CUISINES)]
        neighborhood, lat, lng = NEIGHBORHOODS[idx % len(NEIGHBORHOODS)]
        cover = COVER_PRICES[idx % len(COVER_PRICES)]
        band = price_band_for_cover(cover)
        has_flash = idx % 3 == 0
        if venue is None:
            name = f"{prefix} {LAST_NAMES[idx % len(LAST_NAMES)]}"
            venue = CoreVenue(
                name=name,
                slug=slug,
                summary=f"Formula pranzo {cuisine_label.lower()} a {neighborhood}.",
                description=(
                    f"{name} a {neighborhood}. Carta del mezzogiorno, "
                    f"{'con flash del giorno. ' if has_flash else ''}"
                    f"Fascia calcolata sul coperto {cover} €."
                ),
                primary_cuisine=cuisine_label,
                cuisine_kind=cuisine_kind,
                price_band=band,
                phone=f"+39 02 00{idx:04d}",
                website=f"https://{slug}.demo.tab",
                email=f"sala@{slug}.demo.tab",
                address_line=f"Via Seed {idx + 1}",
                neighborhood=neighborhood,
                city="Milano",
                postal_code="20100",
                country="IT",
                latitude=lat + Decimal(idx % 7) * Decimal("0.0008"),
                longitude=lng + Decimal(idx % 5) * Decimal("0.0006"),
                timezone="Europe/Rome",
                dress_code=DRESS[idx % len(DRESS)],
                cover_url=_photo("cover", slug),
                accepts_meal_vouchers=idx % 2 == 0,
                commission_rate=Decimal("0.1500"),
                subscription_status=(
                    SubscriptionStatus.ACTIVE if idx % 4 != 3 else SubscriptionStatus.INACTIVE
                ),
                subscription_amount=Decimal("149.00") if idx % 4 != 3 else None,
                subscription_started_at=now - timedelta(days=30) if idx % 4 != 3 else None,
                status=VenueStatus.PUBLISHED,
            )
            session.add(venue)
            await session.flush()
            session.add(
                CoreVenueImage(
                    venue_id=venue.id,
                    url=_photo("cover", slug),
                    caption="Sala",
                    sort_order=0,
                )
            )
            session.add(
                CoreVenueImage(
                    venue_id=venue.id,
                    url=_photo("room", slug),
                    caption="Tavoli",
                    sort_order=1,
                )
            )
            await _ensure_owner(session, venue, owners, idx)
            lunch = CoreVenueMenu(
                venue_id=venue.id,
                name="Pranzo di oggi",
                description=f"Portata della casa, cucina {cuisine_label.lower()}.",
                includes="Pane, acqua e caffè.",
                price_amount=cover,
                currency="EUR",
                kind=VenueMenuKind.LUNCH,
                sort_order=0,
                is_published=True,
            )
            session.add(lunch)
            await session.flush()
            session.add(
                CoreVenueMenuImage(
                    menu_id=lunch.id,
                    url=_photo("menu", slug),
                    caption="Carta",
                    sort_order=0,
                )
            )
            lunch_start, lunch_end = _lunch_window_band(idx)
            for weekday in range(1, 7):
                session.add(
                    CoreVenueMenuWindow(
                        menu_id=lunch.id,
                        weekday=weekday,
                        starts_at=lunch_start,
                        ends_at=lunch_end,
                    )
                )
            if has_flash:
                flash_price = (cover * Decimal("0.70")).quantize(Decimal("0.01"))
                flash = CoreVenueMenu(
                    venue_id=venue.id,
                    name="Flash di oggi",
                    description="Tre coperti della carta, prezzo del giorno.",
                    includes="Insalatina, acqua e caffè.",
                    price_amount=flash_price,
                    compare_at_price=cover,
                    currency="EUR",
                    covers_limit=3 + (idx % 4),
                    offer_starts_at=now - timedelta(hours=2),
                    offer_ends_at=now + timedelta(hours=6),
                    kind=VenueMenuKind.FLASH,
                    sort_order=1,
                    is_published=True,
                )
                session.add(flash)
                await session.flush()
                session.add(
                    CoreVenueMenuImage(
                        menu_id=flash.id,
                        url=_photo("flash", slug),
                        caption="Flash",
                        sort_order=0,
                    )
                )
                for weekday in range(1, 7):
                    session.add(
                        CoreVenueMenuWindow(
                            menu_id=flash.id,
                            weekday=weekday,
                            starts_at=time(12, 30),
                            ends_at=time(14, 0),
                        )
                    )
            for weekday in range(1, 7):
                session.add(
                    CoreVenueShift(
                        venue_id=venue.id,
                        weekday=weekday,
                        starts_at=time(12, 30),
                        ends_at=time(14, 30),
                        covers_total=24 + (idx % 12),
                    )
                )
            closed_day = (now + timedelta(days=8 - now.weekday())).date()
            session.add(
                CoreVenueShiftOverride(
                    venue_id=venue.id,
                    service_date=closed_day,
                    starts_at=time(12, 30),
                    ends_at=time(14, 30),
                    covers_total=None,
                    is_closed=True,
                )
            )
            counts["venues"] += 1
        venues.append(venue)
    await session.flush()
    return venues


async def _ensure_owner(
    session: AsyncSession,
    venue: CoreVenue,
    owners: list[AuthUser],
    index: int,
) -> None:
    if not owners:
        return
    owner = owners[index % len(owners)]
    exists = await session.scalar(
        select(CoreVenueMembership.id).where(
            CoreVenueMembership.venue_id == venue.id,
            CoreVenueMembership.user_id == owner.id,
        )
    )
    if exists is None:
        session.add(
            CoreVenueMembership(
                venue_id=venue.id,
                user_id=owner.id,
                role=VenueStaffRole.OWNER,
            )
        )


async def _main() -> None:
    try:
        async with async_session_scope() as session:
            counts = await seed(session)
    finally:
        await get_async_engine().dispose()
    if not counts:
        return
    print("catalog seed:")
    for key, value in counts.items():
        print(f"  {key}: {value}")
    if counts.get("venues") == 0:
        print("già presente (nessuna riga nuova)")


if __name__ == "__main__":
    asyncio.run(_main())
