from web_share.pages import public_brand_image_url, render_share_landing_html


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