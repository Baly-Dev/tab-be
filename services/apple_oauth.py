"""Apple OAuth: client secret JWT, scambio codice, id_token e sign-in."""

from __future__ import annotations

import json
import logging
import uuid
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Any
from urllib.parse import urlencode

import httpx
import jwt
from jwt import PyJWKClient
from sqlalchemy.ext.asyncio import AsyncSession

from auth.errors.oauth_errors import (
    OAuthAccountError,
    OAuthExchangeError,
    OAuthNotConfiguredError,
    OAuthProfileError,
    OAuthSignInError,
    OAuthStateError,
)
from auth.utils.oauth import (
    OAuthAuthorizePayload,
    OAuthSignInResult,
    SocialUserProfile,
    build_frontend_connected_accounts_url,
    build_frontend_redirect_url,
    complete_social_link,
    complete_social_sign_in,
    create_oauth_state,
    oauth_state_jti,
    oauth_state_subject,
    split_full_name,
    verify_oauth_state,
)
from config import OAuthProvider, Settings, get_settings

logger = logging.getLogger(__name__)

APPLE_AUTH_URL = "https://appleid.apple.com/auth/authorize"
APPLE_TOKEN_URL = "https://appleid.apple.com/auth/token"
APPLE_KEYS_URL = "https://appleid.apple.com/auth/keys"
APPLE_ISS = "https://appleid.apple.com"
TOKEN_TYP_APPLE_OAUTH_STATE = "apple_oauth_state"
TOKEN_TYP_APPLE_OAUTH_LINK = "apple_oauth_link"
PROVIDER_LABEL = "Apple"

AppleOAuthError = OAuthSignInError
AppleOAuthNotConfigured = OAuthNotConfiguredError
AppleOAuthStateError = OAuthStateError
AppleOAuthExchangeError = OAuthExchangeError
AppleOAuthProfileError = OAuthProfileError
AppleOAuthAccountError = OAuthAccountError
AppleUserProfile = SocialUserProfile
AppleAuthorizePayload = OAuthAuthorizePayload
AppleSignInResult = OAuthSignInResult


def _normalize_pem(raw: str) -> str:
    key = raw.strip().replace("\\n", "\n")
    return key


class AppleOAuthService:
    """Collo di bottiglia OAuth Apple: authorize, callback, persistenza utente."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    @property
    def is_configured(self) -> bool:
        """True se Services ID, team, key id, PEM e redirect URI backend sono valorizzati."""
        return bool(
            self._settings.apple_oauth_client_id.strip()
            and self._settings.apple_oauth_team_id.strip()
            and self._settings.apple_oauth_key_id.strip()
            and _normalize_pem(self._settings.apple_oauth_private_key)
            and self._settings.apple_oauth_redirect_uri.strip()
        )

    def _require_configured(self) -> None:
        if not self.is_configured:
            raise AppleOAuthNotConfigured("Apple OAuth is not configured")

    def _http_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=30.0)

    def create_client_secret(self) -> str:
        """JWT ES256 firmato con la chiave .p8 (client_secret verso Apple)."""
        self._require_configured()
        now = datetime.now(tz=UTC)
        payload = {
            "iss": self._settings.apple_oauth_team_id.strip(),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(minutes=20)).timestamp()),
            "aud": APPLE_ISS,
            "sub": self._settings.apple_oauth_client_id.strip(),
        }
        return jwt.encode(
            payload,
            _normalize_pem(self._settings.apple_oauth_private_key),
            algorithm="ES256",
            headers={"kid": self._settings.apple_oauth_key_id.strip(), "alg": "ES256"},
        )

    def create_oauth_state(self) -> str:
        """JWT firmato anti-CSRF (``typ=apple_oauth_state``)."""
        self._require_configured()
        return create_oauth_state(
            token_typ=TOKEN_TYP_APPLE_OAUTH_STATE,
            expire_minutes=self._settings.apple_oauth_state_expire_minutes,
        )

    def verify_oauth_state(self, state: str) -> None:
        """Valida state JWT."""
        self._require_configured()
        verify_oauth_state(token_typ=TOKEN_TYP_APPLE_OAUTH_STATE, state=state)

    def build_authorize_payload(self) -> AppleAuthorizePayload:
        """Genera URL Apple e state per avviare il flusso."""
        state = self.create_oauth_state()
        return AppleAuthorizePayload(
            authorization_url=self._authorization_url(state),
            state=state,
        )

    def build_link_authorize_payload(self, user_id: uuid.UUID) -> AppleAuthorizePayload:
        """Avvia collegamento Apple all'utente già autenticato (Settings)."""
        self._require_configured()
        state = create_oauth_state(
            token_typ=TOKEN_TYP_APPLE_OAUTH_LINK,
            expire_minutes=self._settings.apple_oauth_state_expire_minutes,
            subject=str(user_id),
        )
        return AppleAuthorizePayload(
            authorization_url=self._authorization_url(state),
            state=state,
        )

    def _authorization_url(self, state: str) -> str:
        params = {
            "client_id": self._settings.apple_oauth_client_id.strip(),
            "redirect_uri": self._settings.apple_oauth_redirect_uri.strip(),
            "response_type": "code",
            "response_mode": "form_post",
            "scope": "name email",
            "state": state,
        }
        return f"{APPLE_AUTH_URL}?{urlencode(params)}"

    async def exchange_code_for_tokens(self, code: str) -> dict[str, Any]:
        """Scambia authorization code con token Apple."""
        self._require_configured()
        data = {
            "code": code.strip(),
            "client_id": self._settings.apple_oauth_client_id.strip(),
            "client_secret": self.create_client_secret(),
            "redirect_uri": self._settings.apple_oauth_redirect_uri.strip(),
            "grant_type": "authorization_code",
        }
        async with self._http_client() as client:
            response = await client.post(
                APPLE_TOKEN_URL,
                data=data,
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
        if response.status_code != 200:
            logger.warning("Apple token exchange failed: %s", response.text[:500])
            raise AppleOAuthExchangeError("Failed to exchange authorization code")
        return response.json()

    def decode_id_token(self, id_token: str) -> dict[str, Any]:
        """Verifica ``id_token`` con le chiavi pubbliche Apple."""
        self._require_configured()
        try:
            jwks = PyJWKClient(APPLE_KEYS_URL)
            signing_key = jwks.get_signing_key_from_jwt(id_token)
            payload = jwt.decode(
                id_token,
                signing_key.key,
                algorithms=["RS256"],
                audience=self._settings.apple_oauth_client_id.strip(),
                issuer=APPLE_ISS,
            )
        except jwt.PyJWTError as exc:
            raise AppleOAuthExchangeError("Invalid Apple id_token") from exc
        if not isinstance(payload, dict):
            raise AppleOAuthExchangeError("Invalid Apple id_token")
        return payload

    def _parse_user_form(self, raw_user: str | None) -> tuple[str, str]:
        if not raw_user or not raw_user.strip():
            return "User", "User"
        try:
            data = json.loads(raw_user)
        except json.JSONDecodeError:
            return "User", "User"
        if not isinstance(data, dict):
            return "User", "User"
        name = data.get("name")
        if isinstance(name, dict):
            given = str(name.get("firstName") or "").strip()
            family = str(name.get("lastName") or "").strip()
            return given or "User", family or "User"
        if isinstance(name, str) and name.strip():
            return split_full_name(name)
        return "User", "User"

    def _parse_user_profile(
        self,
        raw: dict[str, Any],
        *,
        user_form: str | None = None,
    ) -> AppleUserProfile:
        sub = str(raw.get("sub") or "").strip()
        email = str(raw.get("email") or "").strip().lower()
        verified_raw = raw.get("email_verified")
        email_verified = verified_raw is not False and str(verified_raw).lower() != "false"
        if not sub or not email:
            raise AppleOAuthProfileError("Apple profile missing sub or email")
        given, family = self._parse_user_form(user_form)
        return AppleUserProfile(
            sub=sub,
            email=email,
            email_verified=email_verified,
            given_name=given,
            family_name=family,
            picture=None,
            raw=raw,
        )

    async def fetch_profile_for_code(
        self,
        code: str,
        *,
        user_form: str | None = None,
    ) -> AppleUserProfile:
        """Code → token Apple → id_token normalizzato."""
        token_payload = await self.exchange_code_for_tokens(code)
        id_token = str(token_payload.get("id_token") or "").strip()
        if not id_token:
            raise AppleOAuthExchangeError("Apple did not return an id_token")
        claims = self.decode_id_token(id_token)
        return self._parse_user_profile(claims, user_form=user_form)

    async def sign_in_with_code(
        self,
        db: AsyncSession,
        *,
        code: str,
        state: str,
        user_form: str | None = None,
    ) -> AppleSignInResult:
        """Flusso completo: valida state, profilo Apple, utente DB, token."""
        self.verify_oauth_state(state)
        profile = await self.fetch_profile_for_code(code, user_form=user_form)
        return await complete_social_sign_in(
            db,
            provider=OAuthProvider.APPLE,
            profile=profile,
            provider_label=PROVIDER_LABEL,
        )

    async def link_with_code(
        self,
        db: AsyncSession,
        *,
        code: str,
        state: str,
        user_form: str | None = None,
    ) -> None:
        """Collega Apple all'utente indicato nello state (senza nuova sessione)."""
        payload = verify_oauth_state(token_typ=TOKEN_TYP_APPLE_OAUTH_LINK, state=state)
        user_id = oauth_state_subject(payload)
        profile = await self.fetch_profile_for_code(code, user_form=user_form)
        await complete_social_link(
            db,
            user_id=user_id,
            provider=OAuthProvider.APPLE,
            profile=profile,
            provider_label=PROVIDER_LABEL,
        )

    async def build_frontend_redirect_url(self, result: AppleSignInResult) -> str:
        """Redirect verso FE con handoff monouso nel fragment."""
        return await build_frontend_redirect_url(
            self._settings.apple_oauth_frontend_callback_url,
            result,
        )

    def build_frontend_link_redirect_url(self, *, error: str | None = None) -> str:
        """Redirect verso Settings dopo collegamento (successo o errore)."""
        return build_frontend_connected_accounts_url(
            self._settings.apple_oauth_frontend_callback_url,
            provider=OAuthProvider.APPLE.value,
            error=error,
        )


def secrets_hex() -> str:
    """Retrocompat: JTI state OAuth."""
    return oauth_state_jti()


@lru_cache
def get_apple_oauth_service() -> AppleOAuthService:
    """Dependency FastAPI: client Apple OAuth singleton."""
    return AppleOAuthService()
