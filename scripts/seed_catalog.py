"""Dataset di prova: professional, locali, gruppi, prenotazioni.

Non modifica account già presenti (Elena, admin, super_admin). Inserisce solo
righe seed (email ``pNNN.seed@tab.example``, slug ``seed-…``). Idempotente.

Password dei nuovi professional: la stessa di ``seed_dev`` (``Tab-seed-1``).
"""

from __future__ import annotations

import asyncio
import os
import uuid
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from auth.models.social_account import AuthSocialAccount
from auth.models.user import AuthUser
from auth.utils.passwords import hash_password
from config.constants import (
    AppRole,
    BookingStatus,
    ConnectionStatus,
    Gender,
    GroupInviteStatus,
    GroupMemberRole,
    GroupStatus,
    OAuthProvider,
    OrderStatus,
    PartyKind,
    PaymentMethod,
    PaymentStatus,
    SubscriptionStatus,
    UserStatus,
    VenueCuisineKind,
    VenueMenuKind,
    VenuePriceBand,
    VenueStaffRole,
    VenueStatus,
)
from config.db.async_session import async_session_scope, get_async_engine
from core.models.availability import CoreVenueShift, CoreVenueShiftOverride
from core.models.booking import CoreBooking, CoreOrder
from core.models.connection import CoreProfileConnection
from core.models.group import CoreGroup, CoreGroupInvite, CoreGroupMember
from core.models.interest import CoreInterest
from core.models.interest_category import CoreInterestCategory
from core.models.menu import CoreVenueMenu, CoreVenueMenuImage, CoreVenueMenuWindow
from core.models.organization import CoreOrganization, CoreOrganizationAffiliation
from core.models.profile import CoreProfile
from core.models.user_interest import CoreUserInterest
from core.models.user_role import CoreUserRole
from core.models.usual_venue import CoreUsualVenue
from core.models.venue import CoreVenue, CoreVenueImage, CoreVenueMembership
from core.utils.connections import ordered_profile_connection_pair
from core.utils.venue_price import price_band_for_cover

ROME = ZoneInfo("Europe/Rome")
USER_COUNT = 100
VENUE_COUNT = 48
DEFAULT_PASSWORD = "Tab-seed-1"
EMAIL_FMT = "p{idx:03d}.seed@tab.example"
USERNAME_FMT = "seedp{idx:03d}"
REFERRAL_FMT = "SEED{idx:04d}"

FIRST_NAMES = (
    "Luca",
    "Giulia",
    "Marco",
    "Chiara",
    "Andrea",
    "Francesca",
    "Matteo",
    "Sara",
    "Davide",
    "Elena",
    "Stefano",
    "Valentina",
    "Paolo",
    "Martina",
    "Alessandro",
    "Silvia",
    "Giorgio",
    "Alice",
    "Federico",
    "Ilaria",
    "Riccardo",
    "Beatrice",
    "Nicola",
    "Greta",
    "Simone",
    "Elisa",
    "Lorenzo",
    "Camilla",
)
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
TITLES = (
    "Associate",
    "Senior associate",
    "Counsel",
    "Partner",
    "Product manager",
    "Head of sales",
    "Founder",
    "CFO",
    "Designer",
    "Engineer",
)
ORGS = (
    ("studio-ferri", "Studio Ferri & Associati", "Legale", "Milano"),
    ("north-bridge", "North Bridge Advisory", "Consulenza", "Milano"),
    ("isola-lab", "Isola Lab", "Product", "Milano"),
    ("brera-capital", "Brera Capital", "Finance", "Milano"),
    ("porta-nuova-vc", "Porta Nuova Ventures", "Venture", "Milano"),
    ("navigli-studio", "Navigli Studio", "Design", "Milano"),
    ("citylife-ops", "CityLife Ops", "Operations", "Milano"),
    ("garibaldi-health", "Garibaldi Health", "Healthtech", "Milano"),
    ("cinque-vie-media", "Cinque Vie Media", "Media", "Milano"),
    ("lambrate-works", "Lambrate Works", "Manufacturing", "Milano"),
    ("ticinese-food", "Ticinese Food Co", "Food", "Milano"),
    ("loreto-data", "Loreto Data", "Data", "Milano"),
)
INTEREST_CATEGORIES = (
    ("food", "Cibo", "Cucine e diete"),
    ("work", "Lavoro", "Settori e ruoli"),
    ("city", "Città", "Quartieri e spostamenti"),
)
INTERESTS = (
    ("food", "pesce", "Pesce"),
    ("food", "milanese", "Cucina milanese"),
    ("food", "vegetariano", "Vegetariano"),
    ("food", "bowl", "Piatto unico"),
    ("work", "legal", "Legale"),
    ("work", "product", "Product"),
    ("work", "finance", "Finance"),
    ("work", "design", "Design"),
    ("city", "porta-nuova", "Porta Nuova"),
    ("city", "isola", "Isola"),
    ("city", "brera", "Brera"),
    ("city", "navigli", "Navigli"),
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


def _email(idx: int) -> str:
    return EMAIL_FMT.format(idx=idx)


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


async def _ensure_native_catalog_venues(
    session: AsyncSession,
    users: list[AuthUser],
    counts: dict[str, int],
) -> list[CoreVenue]:
    """Locali dell'elenco nativo. Id fissi, così il preferito non fa 404."""
    venues: list[CoreVenue] = []
    owner = users[0] if users else None
    for row in _NATIVE_CATALOG:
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
            if owner is not None:
                session.add(
                    CoreVenueMembership(
                        venue_id=venue.id,
                        user_id=owner.id,
                        role=VenueStaffRole.OWNER,
                    )
                )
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
            for weekday in range(1, 6):
                session.add(
                    CoreVenueMenuWindow(
                        menu_id=lunch.id,
                        weekday=weekday,
                        starts_at=time(12, 30),
                        ends_at=time(14, 30),
                    )
                )
            counts["venues"] += 1
        venues.append(venue)
    return venues


async def _ensure_elena_past_bookings(
    session: AsyncSession,
    native: list[CoreVenue],
    now: datetime,
    counts: dict[str, int],
) -> None:
    """Storico host per Elena, allineato ai locali dell'app nativa."""
    elena = await session.scalar(
        select(AuthUser).where(AuthUser.email == "elena.ferri@example.com")
    )
    if elena is None:
        return
    by_slug = {str(venue.slug): venue for venue in native}
    specs: list[tuple[str, PartyKind, BookingStatus, int, int, str | None]] = [
        ("casa-ada", PartyKind.SOLO, BookingStatus.COMPLETED, 11, 2, None),
        ("ratana", PartyKind.GROUP, BookingStatus.COMPLETED, 17, 4, "TAB Isola"),
        ("solferino", PartyKind.SOLO, BookingStatus.CANCELLED, 24, 1, None),
    ]
    for slug, kind, status, days_ago, party_size, group_title in specs:
        note = f"elena-native-{slug}"
        exists = await session.scalar(select(CoreBooking.id).where(CoreBooking.note == note))
        if exists is not None:
            continue
        venue = by_slug.get(slug)
        if venue is None:
            continue
        scheduled = (now - timedelta(days=days_ago)).replace(
            hour=13,
            minute=0,
            second=0,
            microsecond=0,
        )
        menus = (
            await session.scalars(
                select(CoreVenueMenu)
                .where(
                    CoreVenueMenu.venue_id == venue.id,
                    CoreVenueMenu.is_published.is_(True),
                )
                .order_by(CoreVenueMenu.sort_order.asc())
                .limit(1)
            )
        ).all()
        menu_id = menus[0].id if menus else None
        booking = CoreBooking(
            venue_id=venue.id,
            menu_id=menu_id,
            host_user_id=elena.id,
            party_kind=kind,
            status=status,
            scheduled_at=scheduled,
            party_size=party_size,
            note=note,
        )
        session.add(booking)
        await session.flush()
        if kind == PartyKind.GROUP and group_title:
            group = CoreGroup(
                booking_id=booking.id,
                host_user_id=elena.id,
                share_code=f"{slug}-past",
                title=group_title,
                status=GroupStatus.CLOSED,
            )
            session.add(group)
            await session.flush()
            session.add(
                CoreGroupMember(
                    group_id=group.id,
                    user_id=elena.id,
                    role=GroupMemberRole.HOST,
                )
            )
        counts["bookings"] += 1
    await session.flush()


async def seed(session: AsyncSession) -> dict[str, int]:
    """Inserisce il dataset se manca. Ritorna conteggi creati."""
    password = _password()
    if password is None:
        print("catalog seed skipped (DEV_SEED_PASSWORD empty)")
        return {}

    counts = {
        "users": 0,
        "venues": 0,
        "groups": 0,
        "bookings": 0,
        "connections": 0,
    }
    password_hash = hash_password(password)
    now = datetime.now(ROME)
    await _ensure_schema(session)

    categories = await _ensure_interests(session)
    orgs = await _ensure_organizations(session)
    users = await _ensure_users(session, password_hash, orgs, categories, counts)
    venues = await _ensure_venues(session, users, now, counts)
    native = await _ensure_native_catalog_venues(session, users, counts)
    await _ensure_elena_past_bookings(session, native, now, counts)
    venues = native + venues
    await _ensure_usual_venues(session, users, venues)
    await _ensure_social(session, users)

    elena = await session.scalar(
        select(AuthUser).where(AuthUser.email == "elena.ferri@example.com")
    )
    if elena is not None:
        for user in users[::11]:
            if user.invited_by_id is None and user.id != elena.id:
                user.invited_by_id = elena.id
    admin_ids = list(
        await session.scalars(
            select(CoreUserRole.user_id).where(CoreUserRole.role == AppRole.SUPER_ADMIN)
        )
    )
    super_admins: list[AuthUser] = []
    for admin_id in admin_ids:
        admin = await session.get(AuthUser, admin_id)
        if admin is not None:
            super_admins.append(admin)
    await _ensure_graph(session, users, venues, elena, super_admins, now, counts)
    if not super_admins:
        print("nessun super_admin in DB: gruppi e connessioni TAB restano tra i professional seed")
    return counts


async def _ensure_interests(session: AsyncSession) -> dict[str, CoreInterest]:
    by_slug: dict[str, CoreInterestCategory] = {}
    for i, (slug, name, description) in enumerate(INTEREST_CATEGORIES):
        row = await session.scalar(
            select(CoreInterestCategory).where(CoreInterestCategory.slug == slug)
        )
        if row is None:
            row = CoreInterestCategory(
                slug=slug,
                name=name,
                description=description,
                sort_order=i,
            )
            session.add(row)
            await session.flush()
        by_slug[slug] = row

    interests: dict[str, CoreInterest] = {}
    for i, (cat, slug, name) in enumerate(INTERESTS):
        row = await session.scalar(select(CoreInterest).where(CoreInterest.slug == slug))
        if row is None:
            row = CoreInterest(
                category_id=by_slug[cat].id,
                slug=slug,
                name=name,
                sort_order=i,
                is_active=True,
            )
            session.add(row)
            await session.flush()
        interests[slug] = row
    return interests


async def _ensure_organizations(session: AsyncSession) -> list[CoreOrganization]:
    rows: list[CoreOrganization] = []
    for slug, name, industry, city in ORGS:
        row = await session.scalar(select(CoreOrganization).where(CoreOrganization.slug == slug))
        if row is None:
            row = CoreOrganization(
                slug=slug,
                name=name,
                industry=industry,
                city=city,
                country="Italia",
                website=f"https://{slug}.demo.tab",
            )
            session.add(row)
            await session.flush()
        rows.append(row)
    return rows


async def _ensure_users(
    session: AsyncSession,
    password_hash: str,
    orgs: list[CoreOrganization],
    interests: dict[str, CoreInterest],
    counts: dict[str, int],
) -> list[AuthUser]:
    interest_slugs = list(interests)
    users: list[AuthUser] = []
    for idx in range(USER_COUNT):
        email = _email(idx)
        user = await session.scalar(select(AuthUser).where(AuthUser.email == email))
        if user is None:
            status = UserStatus.ACTIVE
            verified = datetime.now(UTC)
            if idx == 98:
                status = UserStatus.SUSPENDED
            elif idx == 99:
                status = UserStatus.PENDING
                verified = None
            user = AuthUser(
                email=email,
                username=USERNAME_FMT.format(idx=idx),
                referral_code=REFERRAL_FMT.format(idx=idx),
                password_hash=password_hash,
                status=status,
                email_verified_at=verified,
            )
            session.add(user)
            await session.flush()
            first = FIRST_NAMES[idx % len(FIRST_NAMES)]
            last = LAST_NAMES[idx % len(LAST_NAMES)]
            if idx >= len(LAST_NAMES):
                last = f"{last} {idx}"
            gender = (Gender.MALE, Gender.FEMALE, Gender.PREFER_NOT_TO_SAY)[idx % 3]
            profile = CoreProfile(
                user_id=user.id,
                first_name=first,
                last_name=last,
                birth_date=date(1984 + (idx % 18), 1 + (idx % 12), 1 + (idx % 27)),
                gender=gender.value,
                residence_country="Italia",
                residence_city="Milano",
                office_city="Milano",
                office_neighborhood=NEIGHBORHOODS[idx % len(NEIGHBORHOODS)][0],
                bio=f"Pranzi in zona {NEIGHBORHOODS[idx % len(NEIGHBORHOODS)][0]}.",
                current_company_name=orgs[idx % len(orgs)].name,
                current_job_position=TITLES[idx % len(TITLES)],
                linkedin_url=f"https://www.linkedin.com/in/seed-{idx:03d}",
                preferred_cuisine=CUISINES[idx % len(CUISINES)][1],
                preferred_price_band=list(VenuePriceBand)[idx % 4],
                max_distance_meters=800 + (idx % 8) * 200,
                prefers_meal_vouchers=idx % 2 == 0,
            )
            session.add(profile)
            session.add(CoreUserRole(user_id=user.id, role=AppRole.PROFESSIONAL))
            session.add(
                CoreOrganizationAffiliation(
                    organization_id=orgs[idx % len(orgs)].id,
                    user_id=user.id,
                    title=TITLES[idx % len(TITLES)],
                    is_current=True,
                )
            )
            for offset in range(3):
                slug = interest_slugs[(idx + offset) % len(interest_slugs)]
                session.add(CoreUserInterest(user_id=user.id, interest_id=interests[slug].id))
            profile.refresh_completeness(has_interests=True)
            counts["users"] += 1
        users.append(user)
    await session.flush()
    return users


async def _ensure_venues(
    session: AsyncSession,
    users: list[AuthUser],
    now: datetime,
    counts: dict[str, int],
) -> list[CoreVenue]:
    venues: list[CoreVenue] = []
    for idx in range(VENUE_COUNT):
        slug = f"seed-locale-{idx:02d}"
        venue = await session.scalar(select(CoreVenue).where(CoreVenue.slug == slug))
        cuisine_kind, cuisine_label, prefix = CUISINES[idx % len(CUISINES)]
        neighborhood, lat, lng = NEIGHBORHOODS[idx % len(NEIGHBORHOODS)]
        cover = COVER_PRICES[idx % len(COVER_PRICES)]
        band = price_band_for_cover(cover)
        has_flash = idx % 3 == 0
        if venue is None:
            status = VenueStatus.PUBLISHED
            if idx == 46:
                status = VenueStatus.DRAFT
            elif idx == 47:
                status = VenueStatus.SUSPENDED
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
                status=status,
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
            owner = users[idx % len(users)]
            session.add(
                CoreVenueMembership(
                    venue_id=venue.id,
                    user_id=owner.id,
                    role=VenueStaffRole.OWNER,
                )
            )
            if idx % 5 == 0:
                session.add(
                    CoreVenueMembership(
                        venue_id=venue.id,
                        user_id=users[(idx + 7) % len(users)].id,
                        role=VenueStaffRole.STAFF,
                    )
                )
            lunch = CoreVenueMenu(
                venue_id=venue.id,
                name="Pranzo di oggi",
                description=f"Portata della casa, cucina {cuisine_label.lower()}.",
                includes="Pane, acqua e caffè.",
                price_amount=cover,
                currency="EUR",
                kind=VenueMenuKind.LUNCH,
                sort_order=0,
                is_published=status == VenueStatus.PUBLISHED,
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
            for weekday in range(1, 6):
                session.add(
                    CoreVenueMenuWindow(
                        menu_id=lunch.id,
                        weekday=weekday,
                        starts_at=time(12, 30),
                        ends_at=time(14, 30),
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
                    is_published=status == VenueStatus.PUBLISHED,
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
                for weekday in range(1, 6):
                    session.add(
                        CoreVenueMenuWindow(
                            menu_id=flash.id,
                            weekday=weekday,
                            starts_at=time(12, 30),
                            ends_at=time(14, 0),
                        )
                    )
            for weekday in range(1, 6):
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


async def _ensure_usual_venues(
    session: AsyncSession,
    users: list[AuthUser],
    venues: list[CoreVenue],
) -> None:
    published = [venue for venue in venues if venue.status == VenueStatus.PUBLISHED]
    if not published:
        return
    for idx, user in enumerate(users[:40]):
        for offset in range(3):
            venue = published[(idx + offset * 5) % len(published)]
            exists = await session.scalar(
                select(CoreUsualVenue.id).where(
                    CoreUsualVenue.user_id == user.id,
                    CoreUsualVenue.venue_id == venue.id,
                )
            )
            if exists is None:
                session.add(CoreUsualVenue(user_id=user.id, venue_id=venue.id))
    await session.flush()


async def _ensure_social(session: AsyncSession, users: list[AuthUser]) -> None:
    for user in users[:8]:
        exists = await session.scalar(
            select(AuthSocialAccount.id).where(
                AuthSocialAccount.user_id == user.id,
                AuthSocialAccount.provider == OAuthProvider.LINKEDIN,
            )
        )
        if exists is None:
            session.add(
                AuthSocialAccount(
                    user_id=user.id,
                    provider=OAuthProvider.LINKEDIN,
                    provider_user_id=f"seed-li-{user.username}",
                    email=str(user.email),
                    raw_profile={"headline": "Professional TAB seed"},
                )
            )
    await session.flush()


async def _ensure_graph(
    session: AsyncSession,
    users: list[AuthUser],
    venues: list[CoreVenue],
    elena: AuthUser | None,
    super_admins: list[AuthUser],
    now: datetime,
    counts: dict[str, int],
) -> None:
    published = [venue for venue in venues if venue.status == VenueStatus.PUBLISHED]
    if not published:
        return
    menus_by_venue: dict[object, list[CoreVenueMenu]] = {}
    for venue in published:
        menus_by_venue[venue.id] = list(
            await session.scalars(
                select(CoreVenueMenu).where(
                    CoreVenueMenu.venue_id == venue.id,
                    CoreVenueMenu.is_published.is_(True),
                )
            )
        )

    super_admin = super_admins[0] if super_admins else None
    circle: list[AuthUser] = []
    if super_admin is not None:
        circle.append(super_admin)
    if elena is not None:
        circle.append(elena)
    circle.extend(users[:12])

    busy_users: set[object] = set()
    busy_venue_days: set[tuple[object, object]] = set()
    await _solo_bookings(
        session,
        users,
        published,
        menus_by_venue,
        now,
        counts,
        busy_users,
        busy_venue_days,
    )
    await _groups(
        session,
        users,
        published,
        menus_by_venue,
        circle,
        super_admin,
        elena,
        now,
        counts,
        busy_users,
        busy_venue_days,
    )
    await _connections(session, users, super_admin, elena, counts)


async def _lunch_menu(menus: list[CoreVenueMenu]) -> CoreVenueMenu | None:
    for menu in menus:
        if menu.kind == VenueMenuKind.LUNCH:
            return menu
    return menus[0] if menus else None


async def _flash_menu(menus: list[CoreVenueMenu]) -> CoreVenueMenu | None:
    for menu in menus:
        if menu.kind == VenueMenuKind.FLASH:
            return menu
    return None


def _slot(now: datetime, days: int, hour: int = 13) -> datetime:
    day = (now + timedelta(days=days)).date()
    return datetime(day.year, day.month, day.day, hour, 0, tzinfo=ROME)


def _active_lunch(status: BookingStatus, scheduled: datetime, now: datetime) -> bool:
    """Prenotazione che occupa la fascia: aperta e ancora nel futuro."""
    return status in {
        BookingStatus.DRAFT,
        BookingStatus.REQUESTED,
        BookingStatus.CONFIRMED,
    } and scheduled > now


async def _solo_bookings(
    session: AsyncSession,
    users: list[AuthUser],
    venues: list[CoreVenue],
    menus_by_venue: dict[object, list[CoreVenueMenu]],
    now: datetime,
    counts: dict[str, int],
    busy_users: set[object],
    busy_venue_days: set[tuple[object, object]],
) -> None:
    statuses = (
        BookingStatus.REQUESTED,
        BookingStatus.CONFIRMED,
        BookingStatus.COMPLETED,
        BookingStatus.DECLINED,
        BookingStatus.CANCELLED,
    )
    for idx in range(24):
        note = f"seed-solo-{idx:02d}"
        exists = await session.scalar(select(CoreBooking.id).where(CoreBooking.note == note))
        if exists is not None:
            continue
        venue = venues[idx % len(venues)]
        menus = menus_by_venue.get(venue.id, [])
        menu = await _flash_menu(menus) if idx % 4 == 0 else await _lunch_menu(menus)
        host = users[idx]
        status = statuses[idx % len(statuses)]
        scheduled = _slot(now, -10 + idx)
        if _active_lunch(status, scheduled, now):
            if host.id in busy_users:
                status = BookingStatus.CANCELLED
            else:
                day = scheduled.date()
                while (venue.id, day) in busy_venue_days:
                    scheduled = scheduled + timedelta(days=1)
                    day = scheduled.date()
                busy_users.add(host.id)
                busy_venue_days.add((venue.id, day))
        booking = CoreBooking(
            venue_id=venue.id,
            menu_id=None if menu is None else menu.id,
            host_user_id=host.id,
            party_kind=PartyKind.SOLO,
            status=status,
            scheduled_at=scheduled,
            party_size=1,
            note=note,
        )
        if status in {BookingStatus.CONFIRMED, BookingStatus.DECLINED, BookingStatus.COMPLETED}:
            staff = users[(idx + 3) % len(users)]
            booking.handled_by_user_id = staff.id
            booking.handled_at = scheduled - timedelta(hours=2)
            if status != BookingStatus.DECLINED:
                booking.venue_note = "Confermato in sala"
            else:
                booking.venue_note = "Pieno"
        session.add(booking)
        await session.flush()
        amount = None if menu is None else menu.price_amount
        order = CoreOrder(
            booking_id=booking.id,
            user_id=host.id,
            menu_id=None if menu is None else menu.id,
            covers=1,
            amount=amount,
            currency="EUR",
            payment_method=PaymentMethod.PAY_AT_VENUE
            if menu is None or menu.kind != VenueMenuKind.FLASH
            else PaymentMethod.CARD,
            payment_status=PaymentStatus.PAID
            if status == BookingStatus.COMPLETED
            else PaymentStatus.UNPAID,
            status=OrderStatus.CANCELLED
            if status in {BookingStatus.CANCELLED, BookingStatus.DECLINED}
            else OrderStatus.PLACED,
            seat_committed=status in {BookingStatus.CONFIRMED, BookingStatus.COMPLETED},
        )
        if status == BookingStatus.COMPLETED:
            order.paid_at = scheduled
            if amount is not None:
                order.commission_amount = (amount * Decimal("0.15")).quantize(Decimal("0.01"))
                order.net_amount = amount - order.commission_amount
        session.add(order)
        counts["bookings"] += 1
    await session.flush()


async def _groups(
    session: AsyncSession,
    users: list[AuthUser],
    venues: list[CoreVenue],
    menus_by_venue: dict[object, list[CoreVenueMenu]],
    circle: list[AuthUser],
    super_admin: AuthUser | None,
    elena: AuthUser | None,
    now: datetime,
    counts: dict[str, int],
    busy_users: set[object],
    busy_venue_days: set[tuple[object, object]],
) -> None:
    plans: list[tuple[str, str, AuthUser, list[AuthUser], GroupStatus]] = []
    if super_admin is not None:
        guests = [u for u in circle if u.id != super_admin.id][:5]
        plans.append(
            ("SEEDG-SA-1", "Pranzo TAB Porta Nuova", super_admin, guests, GroupStatus.OPEN)
        )
        plans.append(
            ("SEEDG-SA-2", "Flash con il team", super_admin, guests[1:4], GroupStatus.LOCKED)
        )
    host_a, host_b, host_c = users[1], users[2], users[3]
    sa_guest = [super_admin] if super_admin is not None else []
    elena_guest = [elena] if elena is not None else []
    plans.append(
        (
            "SEEDG000",
            "Tavolo Isola",
            host_a,
            sa_guest + elena_guest + [users[4], users[5]],
            GroupStatus.OPEN,
        )
    )
    plans.append(
        (
            "SEEDG001",
            "Brera advisors",
            host_b,
            sa_guest + [users[6], users[7], users[8]],
            GroupStatus.OPEN,
        )
    )
    plans.append(
        (
            "SEEDG002",
            "CityLife chiuso",
            host_c,
            sa_guest + [users[9]],
            GroupStatus.CLOSED,
        )
    )
    for idx in range(12):
        host = users[10 + idx]
        guests = [users[20 + idx], users[30 + idx], users[40 + idx]]
        plans.append(
            (
                f"SEEDG{idx + 3:03d}",
                f"Tavolo seed {idx + 1}",
                host,
                guests,
                GroupStatus.OPEN,
            )
        )

    for idx, (share, title, host, guests, group_status) in enumerate(plans):
        exists = await session.scalar(select(CoreGroup.id).where(CoreGroup.share_code == share))
        if exists is not None:
            continue
        venue = venues[idx % len(venues)]
        menus = menus_by_venue.get(venue.id, [])
        menu = await _flash_menu(menus) if idx % 5 == 1 else await _lunch_menu(menus)
        unique_guests: list[AuthUser] = []
        seen: set[object] = {host.id}
        for guest in guests:
            if guest is None or guest.id in seen:
                continue
            seen.add(guest.id)
            unique_guests.append(guest)
        occupies = group_status != GroupStatus.CLOSED
        if occupies:
            if host.id in busy_users:
                continue
            unique_guests = [guest for guest in unique_guests if guest.id not in busy_users]
            if not unique_guests:
                continue
        scheduled = _slot(now, 1 + idx, 13)
        day = scheduled.date()
        if occupies:
            while (venue.id, day) in busy_venue_days:
                scheduled = scheduled + timedelta(days=1)
                day = scheduled.date()
            busy_users.add(host.id)
            busy_venue_days.add((venue.id, day))
            for guest in unique_guests:
                busy_users.add(guest.id)
        booking = CoreBooking(
            venue_id=venue.id,
            menu_id=None if menu is None else menu.id,
            host_user_id=host.id,
            party_kind=PartyKind.GROUP,
            status=BookingStatus.CONFIRMED
            if group_status != GroupStatus.CLOSED
            else BookingStatus.COMPLETED,
            scheduled_at=scheduled,
            party_size=1 + len(unique_guests),
            rsvp_deadline=scheduled - timedelta(hours=18),
            note=f"seed-group-{share}",
        )
        session.add(booking)
        await session.flush()
        group = CoreGroup(
            booking_id=booking.id,
            host_user_id=host.id,
            title=title,
            share_code=share,
            status=group_status,
        )
        session.add(group)
        await session.flush()
        session.add(CoreGroupMember(group_id=group.id, user_id=host.id, role=GroupMemberRole.HOST))
        amount = None if menu is None else menu.price_amount
        session.add(
            CoreOrder(
                booking_id=booking.id,
                user_id=host.id,
                menu_id=None if menu is None else menu.id,
                covers=1,
                amount=amount,
                currency="EUR",
                payment_method=PaymentMethod.MEAL_VOUCHER,
                payment_status=PaymentStatus.UNPAID,
                status=OrderStatus.PLACED,
                seat_committed=True,
            )
        )
        for guest in unique_guests:
            session.add(
                CoreGroupMember(
                    group_id=group.id,
                    user_id=guest.id,
                    role=GroupMemberRole.GUEST,
                )
            )
            session.add(
                CoreGroupInvite(
                    group_id=group.id,
                    inviter_id=host.id,
                    invitee_id=guest.id,
                    invitee_email=str(guest.email),
                    token=f"seed-inv-{share}-{guest.username}",
                    status=GroupInviteStatus.ACCEPTED,
                    responded_at=now - timedelta(hours=6),
                )
            )
            session.add(
                CoreOrder(
                    booking_id=booking.id,
                    user_id=guest.id,
                    menu_id=None if menu is None else menu.id,
                    covers=1,
                    amount=amount,
                    currency="EUR",
                    payment_method=PaymentMethod.PAY_AT_VENUE,
                    payment_status=PaymentStatus.UNPAID,
                    status=OrderStatus.PLACED,
                    seat_committed=True,
                )
            )
        pending = users[(50 + idx) % len(users)]
        if pending.id not in seen:
            session.add(
                CoreGroupInvite(
                    group_id=group.id,
                    inviter_id=host.id,
                    invitee_id=pending.id,
                    invitee_email=str(pending.email),
                    token=f"seed-inv-{share}-pending",
                    status=GroupInviteStatus.PENDING,
                )
            )
        if idx % 4 == 0:
            declined = users[(60 + idx) % len(users)]
            session.add(
                CoreGroupInvite(
                    group_id=group.id,
                    inviter_id=host.id,
                    invitee_id=declined.id,
                    invitee_email=str(declined.email),
                    token=f"seed-inv-{share}-declined",
                    status=GroupInviteStatus.DECLINED,
                    responded_at=now - timedelta(days=1),
                )
            )
        if idx % 5 == 0:
            revoked = users[(70 + idx) % len(users)]
            session.add(
                CoreGroupInvite(
                    group_id=group.id,
                    inviter_id=host.id,
                    invitee_id=revoked.id,
                    invitee_email=str(revoked.email),
                    token=f"seed-inv-{share}-revoked",
                    status=GroupInviteStatus.REVOKED,
                    responded_at=now - timedelta(days=2),
                )
            )
        counts["groups"] += 1
        counts["bookings"] += 1
    await session.flush()


async def _connections(
    session: AsyncSession,
    users: list[AuthUser],
    super_admin: AuthUser | None,
    elena: AuthUser | None,
    counts: dict[str, int],
) -> None:
    async def link(
        left: AuthUser,
        right: AuthUser,
        status: ConnectionStatus,
        initiated: AuthUser,
    ) -> None:
        if left.id == right.id:
            return
        low, high = ordered_profile_connection_pair(left.id, right.id)
        exists = await session.scalar(
            select(CoreProfileConnection.id).where(
                CoreProfileConnection.user_low_id == low,
                CoreProfileConnection.user_high_id == high,
            )
        )
        if exists is not None:
            return
        session.add(
            CoreProfileConnection(
                user_low_id=low,
                user_high_id=high,
                status=status,
                initiated_by_id=initiated.id,
            )
        )
        counts["connections"] += 1

    anchors = [user for user in (super_admin, elena) if user is not None]
    for anchor in anchors:
        for peer in users[:16]:
            await link(anchor, peer, ConnectionStatus.ACCEPTED, anchor)
        await link(users[20], anchor, ConnectionStatus.PENDING, users[20])
        await link(anchor, users[21], ConnectionStatus.PENDING, anchor)
        await link(anchor, users[22], ConnectionStatus.BLOCKED, anchor)

    for idx in range(18):
        await link(users[idx], users[idx + 1], ConnectionStatus.ACCEPTED, users[idx])
        await link(users[idx], users[idx + 4], ConnectionStatus.ACCEPTED, users[idx + 4])
    await session.flush()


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
        print(f"  {key}: {value} new")
    print(f"login seed users: {_email(0)} … {_email(USER_COUNT - 1)}")
    print(f"password: {_password()}")
    if counts.get("users") == 0 and counts.get("venues") == 0:
        print("già presente (nessuna riga nuova)")


if __name__ == "__main__":
    asyncio.run(_main())
