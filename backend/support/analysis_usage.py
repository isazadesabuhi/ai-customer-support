from uuid import UUID

from django.db import transaction

from ai.schemas import valid_model
from ai.workflow import StageExecution

from .models import AIStageExecution, AnalysisJob, AnalysisJobStatus


def _identifier(value: str | None, max_length: int) -> str | None:
    return (
        value
        if value is not None and len(value) <= max_length and valid_model(value)
        else None
    )


@transaction.atomic
def record_stage_execution(job_id: UUID, event: StageExecution) -> None:
    # A late worker must not record data after its job has been retired.
    if (
        not AnalysisJob.objects.select_for_update()
        .filter(pk=job_id, status=AnalysisJobStatus.RUNNING)
        .exists()
    ):
        return

    usage = event.usage
    AIStageExecution.objects.create(
        job_id=job_id,
        stage=event.stage.value,
        duration_ms=event.duration_ms,
        prompt_version=_identifier(event.prompt_version, 100),
        provider=_identifier(event.provider, 40),
        model_name=_identifier(event.model, 200),
        provider_request_id=_identifier(event.provider_request_id, 200),
        input_tokens=usage.input_tokens if usage is not None else None,
        output_tokens=usage.output_tokens if usage is not None else None,
        total_tokens=usage.total_tokens if usage is not None else None,
        error_code=event.failure.value if event.failure is not None else None,
        retryable=event.retryable,
    )
