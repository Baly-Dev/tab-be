import inspect

from auth.utils.username import generate_unique_username, username_base


def test_username_base_uses_first_and_last_name() -> None:
    assert username_base(first_name="Mario", last_name="Rossi") == "mario_rossi"


def test_username_helpers_have_no_email_parameter() -> None:
    assert "email" not in inspect.signature(username_base).parameters
    assert "email" not in inspect.signature(generate_unique_username).parameters


def test_username_base_without_names_is_generic() -> None:
    assert username_base(first_name=None, last_name=None) == "user"


def test_username_base_strips_non_letters() -> None:
    assert username_base(first_name="Jean-Luc", last_name="Più") == "jeanluc_pi"