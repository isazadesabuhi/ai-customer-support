from unittest.mock import patch

from django.core import mail
from django.core.mail.backends.locmem import EmailBackend

from accounts.onboarding import deliver_code


def test_sends_code_only_to_invitee_over_configured_transport(settings):
    settings.SUPPORT_ONBOARDING_MAIL_HOST = "smtp.example.test"
    settings.SUPPORT_ONBOARDING_FROM_EMAIL = "workspace@example.test"
    with patch(
        "accounts.onboarding.get_connection", return_value=EmailBackend()
    ) as connection:
        deliver_code("invitee@example.test", "synthetic-code")
    options = connection.call_args.kwargs
    assert options["use_tls"] and options["port"] == 587 and options["timeout"] == 10
    assert options["host"] == "smtp.example.test"
    assert len(mail.outbox) == 1
    message = mail.outbox[0]
    assert message.recipients() == ["invitee@example.test"]
    assert message.from_email == "workspace@example.test"
    assert "synthetic-code" in message.body and "/onboarding" in message.body
