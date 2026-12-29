"""Transactional request and output-budget reservations for new analyses."""

from datetime import UTC, datetime, time, timedelta
from math import ceil

from django.conf import settings
from django.utils import timezone

from ai.configuration import output_budget_configuration
from ai.errors import LLMConfigurationError
from ai.workflow.budget import max_analysis_output_reservation
from config.workspace import workspace_atomic

from .company_usage import effective_output_limit
from .models import AIAnalysisQuota


class AnalysisLimitExceeded(Exception):
    def __init__(self, code: str, retry_after: int):
        self.code = code
        self.retry_after = max(1, retry_after)
        super().__init__(code)


class AnalysisLimitConfigurationError(Exception):
    """An invalid output/retry setting prevents a safe budget reservation."""


def _retry_until_minute(now: datetime, minute_window: datetime) -> int:
    return max(1, ceil((minute_window + timedelta(minutes=1) - now).total_seconds()))


def _retry_until_next_day(now: datetime) -> int:
    next_day = datetime.combine(now.date() + timedelta(days=1), time.min, tzinfo=UTC)
    return max(1, ceil((next_day - now).total_seconds()))


def _locked_daily_quota(*, user, period_start) -> AIAnalysisQuota:
    counter, _ = AIAnalysisQuota.objects.get_or_create(
        user=user, period_start=period_start
    )
    return AIAnalysisQuota.objects.select_for_update().get(pk=counter.pk)


@workspace_atomic
def reserve_chat_output(now):
    quota = _locked_daily_quota(user=None, period_start=now.date())
    _reserve_output(quota, now, None)
    quota.save(update_fields=["output_tokens_reserved"])


def _reserve_output(quota, now, single_stage_cap):
    try:
        max_retries, configured_output_limit = output_budget_configuration()
    except LLMConfigurationError:
        raise AnalysisLimitConfigurationError from None
    output_reservation = (
        max_analysis_output_reservation(configured_output_limit, max_retries)
        if single_stage_cap is None
        else min(configured_output_limit, single_stage_cap) * (max_retries + 1)
    )

    if quota.output_tokens_reserved + output_reservation > effective_output_limit():
        raise AnalysisLimitExceeded(
            "analysis_budget_exhausted", _retry_until_next_day(now)
        )
    quota.output_tokens_reserved += output_reservation
    return output_reservation


@workspace_atomic
def reserve_analysis_quota(
    user, *, now: datetime | None = None, single_stage_cap: int | None = None
) -> int:
    """Lock the global row before the user row in the job admission transaction."""
    now = now or timezone.now()
    period_start = now.date()
    minute_window = now.replace(second=0, microsecond=0)
    global_quota = _locked_daily_quota(user=None, period_start=period_start)
    user_quota = _locked_daily_quota(user=user, period_start=period_start)
    retry_after_day = _retry_until_next_day(now)

    if global_quota.request_count >= settings.AI_ANALYSIS_MAX_REQUESTS_PER_DAY:
        raise AnalysisLimitExceeded("analysis_budget_exhausted", retry_after_day)
    output_reservation = _reserve_output(global_quota, now, single_stage_cap)
    if user_quota.request_count >= settings.AI_ANALYSIS_MAX_REQUESTS_PER_USER_PER_DAY:
        raise AnalysisLimitExceeded("analysis_budget_exhausted", retry_after_day)
    if (
        user_quota.minute_window == minute_window
        and user_quota.minute_request_count
        >= settings.AI_ANALYSIS_RATE_LIMIT_PER_MINUTE
    ):
        raise AnalysisLimitExceeded(
            "analysis_rate_limit_exceeded",
            _retry_until_minute(now, minute_window),
        )

    global_quota.request_count += 1
    global_quota.save(update_fields=["request_count", "output_tokens_reserved"])

    if user_quota.minute_window != minute_window:
        user_quota.minute_window = minute_window
        user_quota.minute_request_count = 0
    user_quota.request_count += 1
    user_quota.minute_request_count += 1
    user_quota.save(
        update_fields=["request_count", "minute_window", "minute_request_count"]
    )
    return output_reservation
