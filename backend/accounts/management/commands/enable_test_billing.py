from datetime import timedelta
from urllib.parse import urlsplit

from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import URLValidator
from django.utils import timezone

from accounts import billing, stripe_test
from accounts.models import BillingAccount, Organization
from config.workspace import shared_workspace_mode, workspace_atomic


class Command(BaseCommand):
    help = "Enable test plans on an already activated standalone company database."

    def add_arguments(self, parser):
        parser.add_argument("--origin", required=True)
        recovery = parser.add_mutually_exclusive_group()
        recovery.add_argument(
            "--recover-session",
            help="Reconcile a known Stripe test Checkout Session after an ambiguous response.",
        )
        recovery.add_argument(
            "--confirm-no-session-for-attempt",
            metavar="UUID",
            help="Release a stale attempt only after checking in Stripe that no matching session or subscription exists.",
        )

    def handle(self, *args, **options):
        origin = options["origin"].rstrip("/")
        if shared_workspace_mode() or not stripe_test.configured():
            raise CommandError(
                "Use the standalone workspace and configure Stripe test credentials and price."
            )
        try:
            URLValidator(schemes=["https", "http"])(origin)
            parts = urlsplit(origin)
            if (
                parts.path
                or parts.username
                or parts.password
                or parts.query
                or parts.fragment
                or parts.scheme != "https"
                and parts.hostname not in {"localhost", "127.0.0.1"}
            ):
                raise ValueError
        except (ValidationError, ValueError):
            raise CommandError(
                "Use a trusted HTTPS workspace origin or a loopback test origin."
            ) from None
        with workspace_atomic():
            org = Organization.objects.select_for_update().filter(active=True).first()
            if org is None:
                raise CommandError("Activate the company first.")
            row, _ = BillingAccount.objects.select_for_update().get_or_create(
                organization=org, defaults={"return_origin": origin}
            )
            if row.return_origin != origin:
                raise CommandError(
                    "This workspace already has a different billing origin."
                )
            sid = options["recover_session"]
            missing = options["confirm_no_session_for_attempt"]
            if missing:
                if (
                    str(row.attempt) != missing
                    or row.status != "pending"
                    or row.session_id
                    or row.started_at is None
                    or timezone.now() - row.started_at < timedelta(days=2)
                ):
                    raise CommandError(
                        "Expected the matching unbound attempt, at least 48 hours old."
                    )
                row.status = "expired"
                row.attempt = None
                row.save(update_fields=["attempt", "status"])
            if sid:
                if not stripe_test.valid_id(sid, "cs_test_") or not row.attempt:
                    raise CommandError(
                        "Expected an existing checkout attempt and a test session ID."
                    )
                try:
                    billing.sync(
                        row, stripe_test.request("GET", "checkout/sessions/" + sid)
                    )
                except stripe_test.ProviderUnavailable:
                    raise CommandError(
                        "Session could not be reconciled with this workspace."
                    ) from None
        self.stdout.write("Workspace test billing is enabled.")
