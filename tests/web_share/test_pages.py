from pathlib import Path

from web_share.pages import BRAND_WORDMARK_PATH, public_brand_image_url, render_share_landing_html


def test_share_html_includes_og_image() -> None:
    html = render_share_landing_html(
        page_title="TAB",
        og_title="TAB",
        og_description="Desc",
        canonical_url="https://api.example/signup?ref=ABC",
        public_api_url="https://api.example",
        deep_link="tab://signup?ref=ABC",
    )
    assert 'property="og:image"' in html
    assert "https://api.example/brand/tab-app-icon.png" in html
    assert public_brand_image_url("https://api.example") == (
        "https://api.example/brand/tab-app-icon.png"
    )


def test_wordmark_png_is_published() -> None:
    asset = Path(__file__).resolve().parents[2] / "static" / "brand" / "tab_wordmark.png"
    assert BRAND_WORDMARK_PATH == "/brand/tab-wordmark.png"
    assert asset.is_file()
    assert asset.stat().st_size > 1000