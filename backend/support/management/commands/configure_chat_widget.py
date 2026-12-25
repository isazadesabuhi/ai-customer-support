from uuid import UUID

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError

from config.browser import frontend_origins
from config.workspace import shared_workspace_mode, workspace_atomic
from support.models import ChatWidget


class Command(BaseCommand):
    help = "Provision or update a chatbot widget in this standalone workspace."

    def add_arguments(self, parser):
        parser.add_argument("--widget-id", type=UUID)
        parser.add_argument("--origin", action="append", default=[])
        parser.add_argument("--enable", action="store_true")

    @workspace_atomic
    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError("Use the standalone workspace settings.")
        values = options["origin"]
        if len(values) > 20 or any(
            "," in value or len(value) > 254 for value in values
        ):
            raise CommandError("Supply up to 20 explicit origins.")
        try:
            origins = frontend_origins(
                ",".join(values),
                local_development=getattr(settings, "DJANGO_ENV", "") == "development",
            )
        except ImproperlyConfigured:
            raise CommandError(
                "Use explicit HTTPS origins or a local development origin."
            ) from None
        if options["enable"] and not origins:
            raise CommandError("An enabled widget requires at least one origin.")
        if options["widget_id"]:
            widget = (
                ChatWidget.objects.select_for_update()
                .filter(pk=options["widget_id"])
                .first()
            )
            if widget is None:
                raise CommandError("Widget not found in this workspace.")
        else:
            widget = ChatWidget()
        widget.enabled = options["enable"]
        widget.allowed_origins = list(dict.fromkeys(origins))
        widget.save()
        self.stdout.write(str(widget.pk))
