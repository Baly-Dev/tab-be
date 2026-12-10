"""Identità fisse per seed locale (team TAB + persone demo per il network)."""

from __future__ import annotations

# email, username, first_name, last_name
TAB_TEAM_ACCOUNTS: tuple[tuple[str, str, str, str], ...] = (
    (
        "kevin.coulibaly@tabapp.net",
        "kevincoulibaly",
        "Kevin",
        "Coulibaly",
    ),
    (
        "francesco.placanica@tabapp.net",
        "francescoplacanica",
        "Francesco",
        "Placanica",
    ),
    (
        "filippo.lamalfa@tabapp.net",
        "filippolamalfa",
        "Filippo",
        "La Malfa",
    ),
)

# + company, job, residence_city (compilati solo alla creazione profilo)
TAB_DEMO_ACCOUNTS: tuple[tuple[str, str, str, str, str, str, str], ...] = (
    (
        "sofia.rossi@tabapp.net",
        "sofiarossi",
        "Sofia",
        "Rossi",
        "Intesa Sanpaolo",
        "Product Manager",
        "Milano",
    ),
    (
        "marco.ferrari@tabapp.net",
        "marcoferrari",
        "Marco",
        "Ferrari",
        "Deloitte",
        "Senior Consultant",
        "Milano",
    ),
    (
        "giulia.conti@tabapp.net",
        "giuliaconti",
        "Giulia",
        "Conti",
        "BCG",
        "Associate",
        "Milano",
    ),
    (
        "luca.bianchi@tabapp.net",
        "lucabianchi",
        "Luca",
        "Bianchi",
        "Satispay",
        "Engineering Lead",
        "Milano",
    ),
    (
        "elena.romano@tabapp.net",
        "elenaromano",
        "Elena",
        "Romano",
        "Luxottica",
        "HR Business Partner",
        "Milano",
    ),
    (
        "andrea.galli@tabapp.net",
        "andreagalli",
        "Andrea",
        "Galli",
        "Amazon",
        "Account Manager",
        "Milano",
    ),
    (
        "chiara.esposito@tabapp.net",
        "chiaraesposito",
        "Chiara",
        "Esposito",
        "Generali",
        "Analyst",
        "Milano",
    ),
    (
        "matteo.costa@tabapp.net",
        "matteocosta",
        "Matteo",
        "Costa",
        "Banca IFIS",
        "Risk Manager",
        "Milano",
    ),
    (
        "valentina.fontana@tabapp.net",
        "valentinafontana",
        "Valentina",
        "Fontana",
        "EY",
        "Auditor",
        "Milano",
    ),
    (
        "davide.lombardi@tabapp.net",
        "davidelombardi",
        "Davide",
        "Lombardi",
        "PwC",
        "Manager",
        "Milano",
    ),
    (
        "federica.ricci@tabapp.net",
        "federicaricci",
        "Federica",
        "Ricci",
        "Moncler",
        "Brand Manager",
        "Milano",
    ),
    (
        "simone.moretti@tabapp.net",
        "simonemoretti",
        "Simone",
        "Moretti",
        "Reply",
        "Solution Architect",
        "Milano",
    ),
)

# Codici invito leggibili usati prima del passaggio a random (migrazione seed).
LEGACY_SEED_REFERRAL_CODES: frozenset[str] = frozenset(
    {
        "KEVINCOU",
        "FRAPLA01",
        "FILPLA01",
        "SOFIAR01",
        "MARFER01",
        "GIUCON01",
        "LUCBIA01",
        "ELEROM01",
        "ANDGAL01",
        "CHIESP01",
        "MATCOS01",
        "VALFON01",
        "DAVLOM01",
        "FEDRIC01",
        "SIMMOR01",
    }
)