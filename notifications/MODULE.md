# Notifications

Inbox in-app + push FCM V1 (testi semplici, ottimizzazione copy in seguito).

## Eventi push V1

- Invito a un TAB (`tab_invite`)
- Prenotazione confermata / annullata (`booking_confirmed`, `booking_cancelled`)
- Benvenuto su TAB (`welcome`)
- Richiesta di follow / accettazione (`connection_request`, `connection_accepted`)

## Env

- `FCM_SERVICE_ACCOUNT_JSON` — JSON del service account Firebase (HTTP v1); vuoto = persistenza inbox + log senza invio push
- `FCM_PROJECT_ID` — ID progetto Firebase; vuoto = `project_id` nel JSON

## Struttura

- `api/v1/` — route HTTP
- `models/` — SQLAlchemy
- `schemas/` — Pydantic
- `services/` — scrittura eventi e adapter canali
- `errors/` — errori HTTP e dominio
