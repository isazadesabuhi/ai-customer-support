from contextlib import contextmanager
from decimal import Decimal, localcontext
from functools import partial

from django.conf import settings
from django.db.models import Count, Exists, OuterRef, Q, Sum
from django.utils import timezone

from ai.metering import observe_attempts
from ai.schemas import valid_model

from .models import (
    AIAnalysisQuota,
    AIStageExecution,
    AIUsageAdmission,
    AIUsageAttempt,
    AIUsagePolicy,
    AIUsagePrice,
)

TOKEN_FIELDS = ("input_tokens", "output_tokens", "total_tokens")


def effective_output_limit():
    override = (
        AIUsagePolicy.objects.filter(pk=1)
        .values_list("daily_output_limit", flat=True)
        .first()
    )
    ceiling = settings.AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY
    return ceiling if override is None else min(ceiling, override)


def admit_usage(request_id, operation, admitted_at):
    return AIUsageAdmission.objects.get_or_create(
        pk=request_id, defaults={"operation": operation, "admitted_at": admitted_at}
    )[0]


def _finish_attempt(attempt, provider, model, usage):
    fields = {key: getattr(usage, key, None) for key in TOKEN_FIELDS}
    if valid_model(provider) and len(provider) <= 40:
        fields["provider"] = provider
    if valid_model(model):
        fields["model_name"] = model
    AIUsageAttempt.objects.filter(pk=attempt.pk, completed=False).update(
        completed=True, observed_at=timezone.now(), **fields
    )


@contextmanager
def meter_job(request_id, operation, admitted_at):
    # Also covers jobs queued by the previous release before the migration.
    admission = admit_usage(request_id, operation, admitted_at)

    def begin(provider, model):
        attempt = AIUsageAttempt.objects.create(
            admission=admission, provider=provider, model_name=model
        )
        return partial(_finish_attempt, attempt)

    with observe_attempts(begin):
        yield


def _subtotal():
    return {"known": None, "reported": 0}


def _bucket():
    return {
        "admissions": 0,
        "admissions_without_attempts": 0,
        "observations": 0,
        "unfinished_attempts": 0,
        **{field: _subtotal() for field in TOKEN_FIELDS},
        "estimated_usd": None,
        "priced_input_observations": 0,
        "priced_output_observations": 0,
    }


def _grouped(query, *group_fields):
    measures = {field + "_sum": Sum(field) for field in TOKEN_FIELDS}
    measures.update({field + "_count": Count(field) for field in TOKEN_FIELDS})
    return (
        query.order_by()
        .values(*group_fields, "provider", "model_name")
        .annotate(observations=Count("pk"), **measures)
    )


def _accumulate(bucket, row, price):
    bucket["observations"] += row["observations"]
    for field in TOKEN_FIELDS:
        known = row[field + "_sum"]
        if known is None:
            continue
        known = int(known)
        count = row[field + "_count"]
        subtotal = bucket[field]
        subtotal["known"] = (subtotal["known"] or 0) + known
        subtotal["reported"] += count
        if price is not None and field in ("input_tokens", "output_tokens"):
            direction = field.removesuffix("_tokens")
            bucket["priced_" + direction + "_observations"] += count
            with localcontext() as context:
                context.prec = 64
                bucket["estimated_usd"] = (bucket["estimated_usd"] or Decimal(0)) + (
                    known * getattr(price, direction + "_rate") / 1_000_000
                )


def usage_report(day):
    operations = {key: _bucket() for key in ("analysis", "summary", "chat_reply")}
    total = _bucket()
    policy = AIUsagePolicy.objects.filter(pk=1).first()
    started = policy.metering_started_at if policy else None
    prices = {
        (p.provider, p.model_name): p
        for p in AIUsagePrice.objects.filter(effective_date__lte=day)
        .order_by("provider", "model_name", "-effective_date")
        .distinct("provider", "model_name")
    }
    admissions = (
        AIUsageAdmission.objects.filter(admitted_at__date=day, counts_as_admission=True)
        .order_by()
        .values("operation")
        .annotate(
            admitted=Count("pk", distinct=True),
            missing=Count("pk", filter=Q(attempts__isnull=True)),
        )
    )
    for row in admissions:
        for bucket in (total, operations[row["operation"]]):
            bucket["admissions"] += row["admitted"]
            bucket["admissions_without_attempts"] += row["missing"]
    attempts = AIUsageAttempt.objects.filter(observed_at__date=day)
    for row in _grouped(attempts, "admission__operation", "completed"):
        price = prices.get((row["provider"], row["model_name"]))
        for bucket in (total, operations[row["admission__operation"]]):
            _accumulate(bucket, row, price)
            if not row["completed"]:
                bucket["unfinished_attempts"] += row["observations"]
    # Older workers can finish after migration. Keep their stage observations
    # when the job has no attempt ledger, without duplicating new-worker stages.
    metered = AIUsageAttempt.objects.filter(admission_id=OuterRef("job_id"))
    legacy = (
        AIStageExecution.objects.filter(recorded_at__date=day)
        .filter(~Exists(metered))
        .exclude(stage__in=("request", "configuration"))
    )
    for row in _grouped(legacy):
        price = prices.get((row["provider"], row["model_name"]))
        for bucket in (total, operations["analysis"]):
            _accumulate(bucket, row, price)
    for bucket in (total, *operations.values()):
        if bucket["estimated_usd"] is not None:
            bucket["estimated_usd"] = format(bucket["estimated_usd"], "f")
    reserved = (
        AIAnalysisQuota.objects.filter(user=None, period_start=day)
        .values_list("output_tokens_reserved", flat=True)
        .first()
    )
    return {
        "date": day,
        "metering_started_at": started,
        "includes_pre_metering_period": started is None or day <= started.date(),
        "reserved_output_tokens": reserved or 0,
        "current_daily_output_limit": effective_output_limit(),
        "operations": operations,
        "total": total,
    }
