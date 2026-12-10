"""Apple OAuth: authorize, callback redirect e sign-in JSON."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Form, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from auth.errors.oauth_errors import OAuthSignInError, OAuthStateError, http_error_from_oauth
from auth.schemas.apple_oauth import (
    AppleAuthorizeResponse,
    AppleSignInRequest,
    AppleSignInResponse,
)
from auth.utils.oauth import decode_oauth_state, oauth_link_error_code
from auth.utils.rate_limit import require_ip_limit
from config.db import get_async_db
from services.apple_oauth import (
    TOKEN_TYP_APPLE_OAUTH_LINK,
    TOKEN_TYP_APPLE_OAUTH_STATE,
    AppleOAuthService,
    get_apple_oauth_service,
)

router = APIRouter()
_PROVIDER_LABEL = "Apple"


@router.get("/apple/authorize", response_model=AppleAuthorizeResponse)
async def apple_authorize(
    apple: AppleOAuthService = Depends(get_apple_oauth_service),
    _: None = Depends(require_ip_limit("oauth")),
) -> AppleAuthorizeResponse:
    """Restituisce URL Apple e ``state`` (CSRF). Il FE reindirizza a ``authorization_url``."""
    try:
        payload = apple.build_authorize_payload()
    except OAuthSignInError as exc:
        raise http_error_from_oauth(exc, provider_label=_PROVIDER_LABEL)
    return AppleAuthorizeResponse(
        authorization_url=payload.authorization_url,
        state=payload.state,
    )


async def _handle_apple_callback(
    *,
    code: str,
    state: str,
    user_form: str | None,
    db: AsyncSession,
    apple: AppleOAuthService,
) -> RedirectResponse:
    state_typ: str | None = None
    try:
        state_typ = str(decode_oauth_state(state).get("typ") or "")
        if state_typ == TOKEN_TYP_APPLE_OAUTH_LINK:
            await apple.link_with_code(db, code=code, state=state, user_form=user_form)
            redirect_url = apple.build_frontend_link_redirect_url()
        elif state_typ == TOKEN_TYP_APPLE_OAUTH_STATE:
            result = await apple.sign_in_with_code(
                db, code=code, state=state, user_form=user_form
            )
            redirect_url = await apple.build_frontend_redirect_url(result)
        else:
            raise OAuthStateError("Invalid OAuth state type")
    except OAuthSignInError as exc:
        if state_typ == TOKEN_TYP_APPLE_OAUTH_LINK:
            return RedirectResponse(
                url=apple.build_frontend_link_redirect_url(error=oauth_link_error_code(exc)),
                status_code=status.HTTP_302_FOUND,
            )
        raise http_error_from_oauth(exc, provider_label=_PROVIDER_LABEL)
    return RedirectResponse(url=redirect_url, status_code=status.HTTP_302_FOUND)


@router.get("/apple/callback")
async def apple_callback_get(
    code: str = Query(min_length=1),
    state: str = Query(min_length=10),
    db: AsyncSession = Depends(get_async_db),
    apple: AppleOAuthService = Depends(get_apple_oauth_service),
    _: None = Depends(require_ip_limit("oauth")),
) -> RedirectResponse:
    """Callback Apple (GET): sign-in o link da Settings."""
    return await _handle_apple_callback(
        code=code, state=state, user_form=None, db=db, apple=apple
    )


@router.post("/apple/callback")
async def apple_callback_post(
    request: Request,
    db: AsyncSession = Depends(get_async_db),
    apple: AppleOAuthService = Depends(get_apple_oauth_service),
    _: None = Depends(require_ip_limit("oauth")),
    code: str = Form(min_length=1),
    state: str = Form(min_length=10),
    user: str | None = Form(default=None),
) -> RedirectResponse:
    """Callback Apple (``response_mode=form_post``): sign-in o link da Settings."""
    _ = request
    return await _handle_apple_callback(
        code=code, state=state, user_form=user, db=db, apple=apple
    )


@router.post("/apple/sign-in", response_model=AppleSignInResponse)
async def apple_sign_in(
    body: AppleSignInRequest,
    db: AsyncSession = Depends(get_async_db),
    apple: AppleOAuthService = Depends(get_apple_oauth_service),
    _: None = Depends(require_ip_limit("oauth")),
) -> AppleSignInResponse:
    """Sign-in con code + state (JSON, senza redirect browser verso il FE)."""
    try:
        result = await apple.sign_in_with_code(
            db, code=body.code, state=body.state, user_form=body.user
        )
    except OAuthSignInError as exc:
        raise http_error_from_oauth(exc, provider_label=_PROVIDER_LABEL)
    return AppleSignInResponse(
        oauth_status=result.oauth_status,
        **result.token_response.model_dump(),
    )
