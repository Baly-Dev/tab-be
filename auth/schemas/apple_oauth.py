"""Schemi API Apple OAuth."""

from pydantic import BaseModel, Field

from auth.schemas.login import TokenResponse


class AppleAuthorizeResponse(BaseModel):
    """Avvio flusso: redirect del browser verso ``authorization_url`` (conservare ``state``)."""

    authorization_url: str
    state: str


class AppleSignInRequest(BaseModel):
    """Alternativa al redirect browser: FE invia code + state dopo callback Apple."""

    code: str = Field(min_length=1, description="Authorization code da Apple.")
    state: str = Field(min_length=10, description="State restituito da GET /apple/authorize.")
    user: str | None = Field(
        default=None,
        description="JSON `user` del primo authorize Apple (nome); opzionale.",
    )


class AppleSignInResponse(TokenResponse):
    """Stessi campi del login + ``oauth_status`` (new_user | existing_user)."""

    oauth_status: str = Field(description="new_user | existing_user")
