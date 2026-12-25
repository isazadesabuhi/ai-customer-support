from math import isfinite
from time import sleep

from django.core.management.base import BaseCommand, CommandError
from django.db import close_old_connections

from ai.errors import LLMConfigurationError
from config.workspace import shared_workspace_mode
from support.analysis import workspace_reply_language
from support.analysis_jobs import process_next_analysis_job
from support.conversation_summaries import process_next_summary_job


class Command(BaseCommand):
    help = "Process queued customer message analyses and conversation summaries."

    def add_arguments(self, parser):
        parser.add_argument(
            "--once", action="store_true", help="Process up to one job and exit."
        )
        parser.add_argument(
            "--poll-interval", type=float, default=2.0, help="Idle delay in seconds."
        )

    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError(
                "Analysis workers require standalone workspace settings."
            )
        delay = options["poll_interval"]
        if not isfinite(delay) or delay <= 0:
            raise CommandError("--poll-interval must be a finite positive number.")
        try:
            workspace_reply_language()
        except LLMConfigurationError as error:
            raise CommandError(str(error)) from None
        processors = (process_next_analysis_job, process_next_summary_job)
        try:
            while True:
                close_old_connections()
                first, second = processors
                processed = first() or second()
                processors = second, first
                if options["once"]:
                    return
                if not processed:
                    sleep(delay)
        except KeyboardInterrupt:
            self.stdout.write("Analysis worker stopped.")
        finally:
            close_old_connections()
