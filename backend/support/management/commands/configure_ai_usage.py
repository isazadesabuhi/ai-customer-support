from datetime import date
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError
from django.utils import timezone

from ai.schemas import valid_model
from config.workspace import shared_workspace_mode, workspace_atomic
from support.models import AIUsagePolicy, AIUsagePrice


class Command(BaseCommand):
    help = "Configure the standalone workspace's AI reservation limit or USD price schedule."

    def add_arguments(self, parser):
        commands = parser.add_subparsers(dest="action", required=True)
        limit = commands.add_parser("limit")
        limit.add_argument(
            "tokens", help="Daily output reservation limit or 'default'."
        )
        price = commands.add_parser("price")
        for name in (
            "provider",
            "model",
            "effective_date",
            "input_rate",
            "output_rate",
        ):
            price.add_argument(name)

    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError("Run with standalone workspace settings.")
        with workspace_atomic():
            policy, _ = AIUsagePolicy.objects.select_for_update().get_or_create(pk=1)
            if options["action"] == "limit":
                raw = options["tokens"]
                if raw != "default" and not (
                    raw.isascii()
                    and raw.isdigit()
                    and len(raw) <= 19
                    and int(raw) <= 2**63 - 1
                ):
                    raise CommandError(
                        "Supply a nonnegative integer limit or 'default'."
                    )
                policy.daily_output_limit = None if raw == "default" else int(raw)
                policy.save(update_fields=["daily_output_limit"])
                return

            provider, model = options["provider"], options["model"]
            if (
                not valid_model(provider)
                or len(provider) > 40
                or not valid_model(model)
            ):
                raise CommandError("Invalid provider or model identifier.")
            try:
                day = date.fromisoformat(options["effective_date"])
                rates = [Decimal(options[key]) for key in ("input_rate", "output_rate")]
                if any(not rate.is_finite() or rate < 0 for rate in rates):
                    raise ValueError
            except (InvalidOperation, ValueError):
                raise CommandError(
                    "Supply a calendar date and finite nonnegative USD rates."
                ) from None
            if day <= timezone.now().date():
                raise CommandError("Schedule prices for a future UTC date.")
            entry = AIUsagePrice(
                provider=provider,
                model_name=model,
                effective_date=day,
                input_rate=rates[0],
                output_rate=rates[1],
            )
            try:
                entry.full_clean()
                entry.save(force_insert=True)
            except (ValidationError, IntegrityError):
                raise CommandError(
                    "Invalid rate precision or an existing price for that date."
                ) from None
