import json

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError

from support.monitoring import monitoring_snapshot


class Command(BaseCommand):
    help = "Print an aggregate, privacy-safe application monitoring snapshot."

    def handle(self, *args, **options):
        try:
            snapshot = monitoring_snapshot()
        except DatabaseError:
            raise CommandError(
                "Monitoring snapshot unavailable; check database connectivity."
            ) from None
        self.stdout.write(json.dumps(snapshot, sort_keys=True, separators=(",", ":")))
