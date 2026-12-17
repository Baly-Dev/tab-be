"""Route pubbliche per anteprime social e redirect deep link."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse

from config import get_settings
from web_share.pages import BRAND_ICON_PATH, BRAND_WORDMARK_PATH, render_share_landing_html

router = APIRouter(include_in_schema=False)

_BRAND_DIR = Path(__file__).resolve().parent.parent / "static" / "brand"
_STATIC_BRAND = _BRAND_DIR / "tab_app_icon.png"
_STATIC_WORDMARK = _BRAND_DIR / "tab_wordmark.png"

_PUBLIC_IMAGE_HEADERS = {
    "Cache-Control": "public, max-age=31536000, immutable",
    "Access-Control-Allow-Origin": "*",
    "Cross-Origin-Resource-Policy": "cross-origin",
}


@router.get(BRAND_ICON_PATH)
async def tab_brand_app_icon() -> FileResponse:
    """Icona ufficiale TAB (allineata all'app icon nativa)."""
    return FileResponse(
        _STATIC_BRAND,
        media_type="image/png",
        filename="tab-app-icon.png",
        headers=_PUBLIC_IMAGE_HEADERS,
    )


@router.get(BRAND_WORDMARK_PATH)
async def tab_brand_wordmark() -> FileResponse:
    """Wordmark TAB per le email transazionali."""
    return FileResponse(
        _STATIC_WORDMARK,
        media_type="image/png",
        filename="tab-wordmark.png",
        headers=_PUBLIC_IMAGE_HEADERS,
    )


@router.get("/signup")
async def share_signup_landing(
    ref: str | None = None,
    tab: str | None = None,
) -> HTMLResponse:
    """Landing invito piattaforma ``?ref=`` (+ opzionale ``tab=`` share code gruppo)."""
    settings = get_settings()
    public = settings.public_api_url.rstrip("/")
    query: list[str] = []
    if ref and ref.strip():
        query.append(f"ref={ref.strip()}")
    if tab and tab.strip():
        query.append(f"tab={tab.strip()}")
    qs = ("?" + "&".join(query)) if query else ""
    canonical = f"{public}/signup{qs}"

    deep_parts: list[str] = []
    if ref and ref.strip():
        deep_parts.append(f"ref={ref.strip()}")
    if tab and tab.strip():
        deep_parts.append(f"tab={tab.strip()}")
    deep_qs = ("?" + "&".join(deep_parts)) if deep_parts else ""
    deep_link = f"tab://signup{deep_qs}"

    body = render_share_landing_html(
        page_title="Invito TAB",
        og_title="Unisciti a TAB",
        og_description="Apri il link per iscriverti a TAB e pranzare con il tuo network.",
        canonical_url=canonical,
        public_api_url=public,
        deep_link=deep_link,
    )
    return HTMLResponse(content=body, headers={"Cache-Control": "public, max-age=300"})


@router.get("/join/{share_code}")
async def share_join_landing(share_code: str) -> HTMLResponse:
    """Landing invito a un TAB (share code gruppo)."""
    code = share_code.strip()
    if not code:
        return RedirectResponse(url="/signup", status_code=302)
    settings = get_settings()
    public = settings.public_api_url.rstrip("/")
    canonical = f"{public}/join/{code}"
    deep_link = f"tab://join/{code}"
    body = render_share_landing_html(
        page_title="Invito a un TAB",
        og_title="Sei invitato a un TAB",
        og_description="Apri il link per entrare nel tavolo su TAB.",
        canonical_url=canonical,
        public_api_url=public,
        deep_link=deep_link,
    )
    return HTMLResponse(content=body, headers={"Cache-Control": "public, max-age=300"})


@router.get("/circle/{share_code}")
async def share_circle_landing(share_code: str) -> HTMLResponse:
    """Landing invito a un TAB Group persistente."""
    code = share_code.strip()
    if not code:
        return RedirectResponse(url="/signup", status_code=302)
    settings = get_settings()
    public = settings.public_api_url.rstrip("/")
    canonical = f"{public}/circle/{code}"
    deep_link = f"tab://circle/{code}"
    body = render_share_landing_html(
        page_title="Invito a un TAB Group",
        og_title="Sei invitato a un TAB Group",
        og_description="Apri il link per entrare nel cerchio su TAB.",
        canonical_url=canonical,
        public_api_url=public,
        deep_link=deep_link,
    )
    return HTMLResponse(content=body, headers={"Cache-Control": "public, max-age=300"})