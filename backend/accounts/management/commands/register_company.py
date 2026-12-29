from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email

from accounts.onboarding import EnrollmentError, MailUnavailable, start_registration
from config.workspace import shared_workspace_mode


class Command(BaseCommand):
    help = "Start verified company registration in a provisioned standalone workspace."

    def add_arguments(self, parser):
        parser.add_argument("--company", required=True)
        parser.add_argument("--verified-owner-email", required=True)

    def handle(self, *args, **options):
        name = options["company"].strip()
        email = options["verified_owner_email"].strip()
        if shared_workspace_mode() or not 1 <= len(name) <= 120 or len(email) > 254:
            raise CommandError(
                "Use a standalone workspace, valid company name and verified email."
            )
        try:
            validate_email(email)
            start_registration(name, email)
        except ValidationError:
            raise CommandError("A valid verified owner email is required.") from None
        except (EnrollmentError, MailUnavailable) as error:
            raise CommandError(str(error)) from None
        self.stdout.write("Activation invitation sent.")
