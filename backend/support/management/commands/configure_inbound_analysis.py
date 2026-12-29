from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError

from config.workspace import shared_workspace_mode
from support.automation_actor import can_analyze_automatically
from support.inbound_email import normalize_email
from support.models import EmailMailbox


class Command(BaseCommand):
    help = "Configure automatic analysis for one Postmark mailbox."

    def add_arguments(self, parser):
        parser.add_argument("--recipient", required=True, type=normalize_email)
        actor = parser.add_mutually_exclusive_group(required=True)
        actor.add_argument("--actor-id", type=int)
        actor.add_argument("--disable", action="store_true")

    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError(
                "Use standalone workspace settings to configure automatic analysis."
            )
        actor = None
        if not options["disable"]:
            actor = get_user_model().objects.filter(pk=options["actor_id"]).first()
            if not can_analyze_automatically(actor):
                raise CommandError(
                    "Choose an active support account with analysis permission."
                )
        updated = EmailMailbox.objects.filter(recipient=options["recipient"]).update(
            analysis_actor=actor
        )
        if not updated:
            raise CommandError(
                "Configure the mailbox before enabling automatic analysis."
            )
        self.stdout.write("Automatic analysis configuration updated.")
