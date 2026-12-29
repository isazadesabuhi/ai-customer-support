from uuid import UUID

from django.core.management.base import BaseCommand, CommandError

from config.workspace import shared_workspace_mode, workspace_atomic
from support.chat_settings import normalize_widget_origins, widget_access_revision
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
        try:
            origins = normalize_widget_origins(options["origin"])
        except ValueError as error:
            raise CommandError(str(error)) from None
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
        widget.access_revision = widget_access_revision(
            widget, enabled=options["enable"], origins=origins
        )
        widget.enabled = options["enable"]
        widget.allowed_origins = origins
        widget.revision += 1
        widget.save()
        self.stdout.write(str(widget.pk))
