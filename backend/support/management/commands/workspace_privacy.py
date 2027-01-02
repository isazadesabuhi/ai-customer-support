import json
import os
import tempfile
from datetime import timedelta
from pathlib import Path
from uuid import UUID, uuid4

from django.core import signing
from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from config.workspace import shared_workspace_mode, workspace_atomic
from support import models as m
from support import privacy

SALT = "support.privacy.restore.v1"


def save_receipt_file(destination, token):
    """Expose the complete file under a fresh name only after the write succeeds."""
    try:
        fd, temporary = tempfile.mkstemp(dir=destination.parent, prefix=".receipt-")
        published = False
        try:
            with os.fdopen(fd, "w", encoding="ascii") as output:
                output.write(token)
                output.flush()
                os.fsync(output.fileno())
            if os.name == "nt":
                # Windows rename refuses to replace an existing destination.
                os.rename(temporary, destination)
            else:
                os.link(temporary, destination)
            published = True
        finally:
            try:
                Path(temporary).unlink(missing_ok=True)
            except OSError as error:
                if published:
                    raise CommandError(
                        "Recovery file saved. Remove the restricted staging copy."
                    ) from error
                raise
    except FileExistsError as error:
        raise CommandError(
            "Recovery file already exists. Use a new filename."
        ) from error
    except OSError as error:
        raise CommandError("Could not save the recovery file.") from error


class Command(BaseCommand):
    help = "Manage the current standalone workspace's privacy policy, retention and restore receipts."

    def add_arguments(self, parser):
        commands = parser.add_subparsers(dest="action", required=True)
        configure = commands.add_parser("configure")
        configure.add_argument("--version", type=int, required=True)
        configure.add_argument("--owner", required=True)
        configure.add_argument(
            "--except-customer", type=UUID, action="append", default=[]
        )
        configure.add_argument(
            "--except-document", type=UUID, action="append", default=[]
        )
        for key in (
            "expired-proof-days",
            "expired-invitation-days",
            "operation-days",
            "recovery-days",
            "closed-customer-days",
            "withdrawn-document-days",
        ):
            configure.add_argument("--" + key, type=int)
        for name in ("preview-retention", "apply-retention"):
            command = commands.add_parser(name)
            command.add_argument("--version", type=int, required=True)
            command.add_argument("--as-of", required=True)
            command.add_argument("--customer-after", type=UUID)
            command.add_argument("--document-after", type=UUID)
            if name == "apply-retention":
                command.add_argument("--actor", required=True)
        for name in ("save-receipts", "replay-receipts"):
            command = commands.add_parser(name)
            command.add_argument("file", type=Path)
            if name == "replay-receipts":
                command.add_argument(
                    "--isolated-restore", required=True, action="store_true"
                )

    def handle(self, *args, **options):
        if shared_workspace_mode():
            raise CommandError("Use standalone settings for one workspace.")
        action = options["action"]
        if action == "configure":
            with workspace_atomic():
                policy = (
                    m.PrivacyPolicy.objects.select_for_update().filter(pk=1).first()
                )
                if options["version"] != (policy.version + 1 if policy else 1):
                    raise CommandError("Supply the next consecutive policy version.")
                owner = options["owner"].strip()
                if not owner or len(owner) > 80:
                    raise CommandError("Supply a policy owner of 1–80 characters.")
                fields = {
                    k: options[k]
                    for k in (
                        "expired_proof_days",
                        "expired_invitation_days",
                        "operation_days",
                        "recovery_days",
                        "closed_customer_days",
                        "withdrawn_document_days",
                    )
                }
                if any(v is not None and not 1 <= v <= 36500 for v in fields.values()):
                    raise CommandError("Retention durations must be 1–36500 days.")
                exceptions = {
                    kind: [str(pk) for pk in options["except_" + kind]]
                    for kind in ("customer", "document")
                }
                m.PrivacyPolicy.objects.update_or_create(
                    pk=1,
                    defaults={
                        "version": options["version"],
                        "owner": owner,
                        "exceptions": exceptions,
                        **fields,
                    },
                )
                m.PrivacyPolicyRevision.objects.create(
                    version=options["version"],
                    owner=owner,
                    durations={
                        **fields,
                        "exception_counts": {
                            kind: len(items) for kind, items in exceptions.items()
                        },
                    },
                )
            return
        with privacy.privacy_transaction():
            policy = m.PrivacyPolicy.objects.filter(pk=1).first()
            if not policy:
                if action == "preview-retention":
                    return json.dumps({"enabled": False})
                raise CommandError("No approved workspace policy.")
            if action.endswith("-retention"):
                return json.dumps(self.retention(policy, options))
            if action == "save-receipts":
                records = list(
                    m.PrivacyRecoveryRecord.objects.order_by("operation_id").values(
                        "operation_id", "target_id", "kind", "erased_at"
                    )
                )
                for row in records:
                    row.update(
                        operation_id=str(row["operation_id"]),
                        target_id=str(row["target_id"]),
                        erased_at=row["erased_at"].isoformat(),
                    )
                suppressed = list(
                    m.ErasedEmailEvent.objects.values_list("pk", flat=True)
                )
                token = signing.dumps(
                    {
                        "workspace": str(policy.workspace_id),
                        "through": privacy.snapshot_time().isoformat(),
                        "records": records,
                        "suppressed": suppressed,
                    },
                    salt=SALT,
                )
                save_receipt_file(options["file"], token)
                return f"Saved {len(records)} restricted recovery records."
            try:
                bundle = signing.loads(
                    options["file"].read_text(encoding="ascii"), salt=SALT
                )
            except (OSError, ValueError, signing.BadSignature) as error:
                raise CommandError("Recovery file unavailable or invalid.") from error
            if bundle["workspace"] != str(policy.workspace_id):
                raise CommandError("Recovery file belongs to another workspace.")
            m.ErasedEmailEvent.objects.bulk_create(
                [m.ErasedEmailEvent(fingerprint=key) for key in bundle["suppressed"]],
                ignore_conflicts=True,
            )
            for record in bundle["records"]:
                kind, target = record["kind"], record["target_id"]
                if kind == "customer" and m.Customer.objects.filter(pk=target).exists():
                    privacy.erase_customer(privacy.customer_scope(target))
                elif kind == "document":
                    m.KnowledgeDocument.objects.filter(pk=target).delete()
                m.PrivacyRecoveryRecord.objects.get_or_create(
                    operation_id=record["operation_id"],
                    defaults={
                        "kind": kind,
                        "target_id": target,
                        "erased_at": parse_datetime(record["erased_at"]),
                    },
                )
            return f"Reconciled {len(bundle['records'])} erasures through {bundle['through']}."

    def retention(self, policy, options):
        started_at = timezone.now()
        apply = options["action"] == "apply-retention"
        actor = options.get("actor", "").strip()
        if apply and not 1 <= len(actor) <= 80:
            raise CommandError("Supply the responsible operator reference.")
        stamp = parse_datetime(options["as_of"])
        if (
            not stamp
            or timezone.is_naive(stamp)
            or stamp > timezone.now()
            or policy.version != options["version"]
        ):
            raise CommandError(
                "Supply the current policy version and a timezone-aware cutoff no later than now."
            )
        result = {
            "version": policy.version,
            "as_of": stamp.isoformat(),
            "categories": {},
        }
        rules = [
            (
                "expired_proofs",
                policy.expired_proof_days,
                m.ChatSession.objects.exclude(proof_digest=""),
                "proof_expires_at",
            ),
            (
                "unanswered_feedback_invitations",
                policy.expired_invitation_days,
                m.FeedbackInvitation.objects.filter(response__isnull=True),
                "expires_at",
            ),
            (
                "operation_audits",
                policy.operation_days,
                m.PrivacyOperation.objects.all(),
                "created_at",
            ),
            (
                "restore_receipts",
                policy.recovery_days,
                m.PrivacyRecoveryRecord.objects.all(),
                "erased_at",
            ),
        ]
        for category, days, rows, anchor in rules:
            if days is None:
                result["categories"][category] = {"enabled": False}
                continue
            cutoff = stamp - timedelta(days=days)
            eligible = rows.filter(**{anchor + "__lte": cutoff})
            ids = list(
                eligible.order_by(anchor, "pk").values_list("pk", flat=True)[:100]
            )
            result["categories"][category] = {
                "cutoff": cutoff.isoformat(),
                "batch": len(ids),
            }
            if apply:
                batch = eligible.filter(pk__in=ids)
                if category == "expired_proofs":
                    batch.update(
                        proof_digest="", proof_expires_at=None, proof_link=None
                    )
                else:
                    batch.delete()
        self.content_retention(policy, options, stamp, result, apply)
        if apply:
            op = m.PrivacyOperation.objects.create(
                operator_ref=actor,
                action="retention",
                created_at=started_at,
                status="completed",
                policy_version=policy.version,
                counts={
                    key: row.get("batch", 0)
                    for key, row in result["categories"].items()
                },
                finished_at=timezone.now(),
            )
            result["operation_id"] = str(op.pk)
        return result

    def content_retention(self, policy, options, stamp, result, apply):
        for kind, days in (
            ("customer", policy.closed_customer_days),
            ("document", policy.withdrawn_document_days),
        ):
            if days is None:
                result["categories"][kind] = {"enabled": False}
                continue
            cutoff = stamp - timedelta(days=days)
            if kind == "document":
                rows = m.KnowledgeDocument.objects.filter(
                    publication="withdrawn", updated_at__lte=cutoff
                )
            else:
                # The policy anchor is the last profile, ticket, message, order
                # or feedback activity. Active relationships require human review.
                active_tickets = m.Conversation.objects.filter(
                    ~Q(status="closed")
                    | Q(updated_at__gt=cutoff)
                    | Q(messages__created_at__gt=cutoff)
                    | Q(feedbackinvitation__response__submitted_at__gt=cutoff)
                )
                rows = (
                    m.Customer.objects.filter(updated_at__lte=cutoff)
                    .exclude(pk__in=active_tickets.values("customer_id"))
                    .exclude(
                        pk__in=m.SupportOrder.objects.filter(
                            status_as_of__gt=cutoff
                        ).values("customer_id")
                    )
                    .exclude(
                        pk__in=m.CustomerAccountLink.objects.filter(
                            is_active=True
                        ).values("customer_id")
                    )
                )
            excluded = policy.exceptions.get(kind, [])
            held = rows.filter(pk__in=excluded).count()
            rows = rows.exclude(pk__in=excluded)
            if options[kind + "_after"]:
                rows = rows.filter(pk__gt=options[kind + "_after"])
            keys = list(rows.order_by("pk").values_list("pk", flat=True)[:11])
            summary = {
                "cutoff": cutoff.isoformat(),
                "batch": 0,
                "review_required": 0,
                "exceptions": held,
                "more": len(keys) > 10,
            }
            if len(keys) > 10:
                summary["next_after"] = str(keys[9])
            for key in keys[:10]:
                try:
                    scope, _, _ = privacy.reviewed_scope(kind, key)
                except privacy.PrivacyConflict:
                    summary["review_required"] += 1
                    continue
                summary["batch"] += 1
                if apply:
                    if kind == "customer":
                        privacy.erase_customer(scope)
                    else:
                        scope["documents"].delete()
                    m.PrivacyRecoveryRecord.objects.create(
                        operation_id=uuid4(), target_id=key, kind=kind
                    )
                    m.PrivacyOperation.objects.filter(
                        action=kind + "_erasure", target_id=key, status="preview"
                    ).update(
                        status="superseded",
                        target_id=None,
                        scope_digest="",
                        finished_at=timezone.now(),
                    )
            result["categories"][kind] = summary
