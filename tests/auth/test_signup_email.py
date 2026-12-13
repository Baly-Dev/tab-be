from types import SimpleNamespace

from auth.api.v1.signup import signup_email_is_available


def test_missing_user_can_sign_up() -> None:
    assert signup_email_is_available(None) is True


def test_oauth_pending_can_finish_signup() -> None:
    user = SimpleNamespace(
        is_oauth_pending=lambda: True,
    )
    assert signup_email_is_available(user) is True


def test_existing_account_cannot_sign_up_again() -> None:
    user = SimpleNamespace(
        is_oauth_pending=lambda: False,
    )
    assert signup_email_is_available(user) is False
