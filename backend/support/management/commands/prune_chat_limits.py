from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from config.workspace import shared_workspace_mode
from support.chat_limits import COUNTER_RETENTION
from support.models import ChatRateBucket


class Command(BaseCommand):
    help = "Delete expired chat abuse-prevention counters in a standalone workspace."

    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError("Use the standalone workspace settings.")
        deleted, _ = ChatRateBucket.objects.filter(
            window__lt=timezone.now() - COUNTER_RETENTION
        ).delete()
        self.stdout.write(f"Deleted {deleted} expired chat counters.")
