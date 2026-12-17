"""HTML con meta Open Graph per anteprime link (logo TAB ufficiale)."""

from __future__ import annotations

import html

BRAND_ICON_PATH = "/brand/tab-app-icon.png"
BRAND_WORDMARK_PATH = "/brand/tab-wordmark.png"


def public_brand_image_url(public_api_url: str) -> str:
    """URL assoluto dell'icona app (stesso asset dell'icona nativa)."""
    return f"{public_api_url.rstrip('/')}{BRAND_ICON_PATH}"


def render_share_landing_html(
    *,
    page_title: str,
    og_title: str,
    og_description: str,
    canonical_url: str,
    public_api_url: str,
    deep_link: str,
) -> str:
    """Pagina minimale: crawler social leggono OG; browser tenta deep link ``tab://``."""
    image = public_brand_image_url(public_api_url)
    safe_title = html.escape(page_title, quote=True)
    safe_og_title = html.escape(og_title, quote=True)
    safe_desc = html.escape(og_description, quote=True)
    safe_canonical = html.escape(canonical_url, quote=True)
    safe_image = html.escape(image, quote=True)
    safe_deep = html.escape(deep_link, quote=True)
    return f"""<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe_title}</title>
  <link rel="canonical" href="{safe_canonical}">
  <meta name="description" content="{safe_desc}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="TAB">
  <meta property="og:title" content="{safe_og_title}">
  <meta property="og:description" content="{safe_desc}">
  <meta property="og:url" content="{safe_canonical}">
  <meta property="og:image" content="{safe_image}">
  <meta property="og:image:alt" content="TAB">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{safe_og_title}">
  <meta name="twitter:description" content="{safe_desc}">
  <meta name="twitter:image" content="{safe_image}">
  <link rel="icon" href="{safe_image}" type="image/png">
  <link rel="apple-touch-icon" href="{safe_image}">
  <style>
    body {{ font-family: system-ui, sans-serif; margin: 2rem; color: #1a1a1a; }}
    a {{ color: #124650; }}
  </style>
  <script>
    (function () {{
      var deep = "{safe_deep}";
      try {{
        window.location.replace(deep);
      }} catch (e) {{}}
    }})();
  </script>
</head>
<body>
  <p><strong>{safe_og_title}</strong></p>
  <p>{safe_desc}</p>
  <p><a href="{safe_deep}">Apri in TAB</a></p>
</body>
</html>"""