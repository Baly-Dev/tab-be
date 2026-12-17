from services.brevo import BrevoService


class _Settings:
    public_api_url = "https://api.example/"
    brevo_email_verification_link_param = "verification_url"
    brevo_email_verification_first_name_param = "first_name"


def test_logo_url_and_name_fallback() -> None:
    service = BrevoService(settings=_Settings())  # type: ignore[arg-type]
    assert service.logo_url() == "https://api.example/brand/tab-wordmark.png"
    named = service._verification_template_params(link="https://app/verify", first_name="Ada")
    assert named["first_name"] == "Ada"
    blank = service._verification_template_params(link="https://app/verify", first_name="")
    assert blank["first_name"] == ""
