from os import getenv

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError

from config.workspace import shared_workspace_mode, workspace_atomic
from support.inbound_email import normalize_email
from support.models import EmailMailbox


class Command(BaseCommand):
    help = (
        "Configure an authenticated Postmark webhook mailbox in a standalone workspace."
    )

    def add_arguments(self, parser):
        parser.add_argument("--recipient", required=True, type=normalize_email)
        sender = parser.add_mutually_exclusive_group()
        sender.add_argument("--outbound-sender", type=normalize_email)
        sender.add_argument("--disable-outbound", action="store_true")
        parser.add_argument("--disable", action="store_true")

    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError(
                "Use standalone workspace settings to configure a mailbox."
            )
        recipient = normalize_email(options["recipient"])
        if options["disable"]:
            EmailMailbox.objects.filter(recipient=recipient).update(active=False)
        else:
            secret = getenv("POSTMARK_WEBHOOK_SECRET", "")
            if (
                not 32 <= len(secret) <= 128
                or not secret.isascii()
                or not secret.isprintable()
                or any(character.isspace() for character in secret)
            ):
                raise CommandError(
                    "Set POSTMARK_WEBHOOK_SECRET to 32–128 non-whitespace ASCII characters."
                )
            with workspace_atomic():
                sender = {}
                if options["outbound_sender"]:
                    sender["outbound_sender"] = options["outbound_sender"]
                elif options["disable_outbound"]:
                    sender["outbound_sender"] = ""
                EmailMailbox.objects.update_or_create(
                    recipient=recipient,
                    defaults={
                        "credential_hash": make_password(secret),
                        "active": True,
                        **sender,
                    },
                )
        self.stdout.write("Postmark mailbox updated.")
