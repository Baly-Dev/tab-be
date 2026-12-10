"""OAuth handoff redirect URL shape."""

from auth.utils.oauth_handoff import handoff_redirect_url


def test_handoff_redirect_custom_scheme_uses_query() -> None:
    url = handoff_redirect_url("tab://auth/oauth/callback", "abc123token")
    assert url.startswith("tab://auth/oauth/callback?")
    assert "handoff=abc123token" in url
    assert "#" not in url


def test_handoff_redirect_https_uses_fragment() -> None:
    url = handoff_redirect_url("https://app.example.com/auth/callback", "abc123token")
    assert url == "https://app.example.com/auth/callback#handoff=abc123token"