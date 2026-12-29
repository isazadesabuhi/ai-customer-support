"""Transactional request and output-budget reservations for new analyses."""

from datetime import UTC, datetime, time, timedelta
from math import ceil

from django.conf import settings
from django.utils import timezone

from ai.configuration import output_budget_configuration
from ai.errors import LLMConfigurationError
from ai.workflow.budget import max_analysis_output_reservation
from config.workspace import workspace_atomic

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
def reserve_analysis_quota(
    user, *, now: datetime | None = None, single_stage_cap: int | None = None
) -> int:
    """Reserve one new workflow's request and worst-case output budget.

    The global row is always locked before the user row. Caller job creation is
    in the same outer transaction, so failed inserts roll these counters back.
    """
    now = now or timezone.now()
    period_start = now.date()
    minute_window = now.replace(second=0, microsecond=0)
    try:
        max_retries, configured_output_limit = output_budget_configuration()
    except LLMConfigurationError:
        raise AnalysisLimitConfigurationError from None
    output_reservation = (
        max_analysis_output_reservation(configured_output_limit, max_retries)
        if single_stage_cap is None
        else min(configured_output_limit, single_stage_cap) * (max_retries + 1)
    )

    # Lock acquisition order is stable across all requests and application workers.
    global_quota = _locked_daily_quota(user=None, period_start=period_start)
    user_quota = _locked_daily_quota(user=user, period_start=period_start)
    retry_after_day = _retry_until_next_day(now)

    if global_quota.request_count >= settings.AI_ANALYSIS_MAX_REQUESTS_PER_DAY:
        raise AnalysisLimitExceeded("analysis_budget_exhausted", retry_after_day)
    if (
        global_quota.output_tokens_reserved + output_reservation
        > settings.AI_ANALYSIS_MAX_OUTPUT_TOKENS_PER_DAY
    ):
        raise AnalysisLimitExceeded("analysis_budget_exhausted", retry_after_day)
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
    global_quota.output_tokens_reserved += output_reservation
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
