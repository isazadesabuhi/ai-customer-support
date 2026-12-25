from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from config.workspace import shared_workspace_mode
from support.chat_sessions import ChatError, issue_chat_proof


class Command(BaseCommand):
    help = "Issue a one-time chat proof after independently verifying the customer."

    def add_arguments(self, parser):
        parser.add_argument("--session", type=UUID, required=True)
        parser.add_argument("--verified-link", type=int, required=True)

    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError("Use the standalone workspace settings.")
        try:
            return issue_chat_proof(options["session"], options["verified_link"])
        except ChatError:
            raise CommandError(
                "No proof is available for that active session and link."
            ) from None
