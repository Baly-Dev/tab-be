import re

from auth.utils.referral_code import REFERRAL_CODE_LENGTH, generate_referral_code


def test_generate_referral_code_shape() -> None:
    code = generate_referral_code()
    assert len(code) == REFERRAL_CODE_LENGTH
    assert re.fullmatch(r"[A-Z0-9]+", code)