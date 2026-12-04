# Notifications

Inbox in-app + push FCM V1 (testi semplici, ottimizzazione copy in seguito).

## Eventi push V1

- Invito a un TAB (`tab_invite`)
- Prenotazione confermata / annullata (`booking_confirmed`, `booking_cancelled`)
- Benvenuto su TAB (`welcome`)
- Richiesta di follow / accettazione (`connection_request`, `connection_accepted`)

## Env

- `FCM_SERVER_KEY` — chiave server Firebase; vuota = persistenza inbox + log senza invio push

## Struttura

- `api/v1/` — route HTTP
- `models/` — SQLAlchemy
- `schemas/` — Pydantic
- `services/` — scrittura eventi e adapter canali
- `errors/` — errori HTTP e dominio
