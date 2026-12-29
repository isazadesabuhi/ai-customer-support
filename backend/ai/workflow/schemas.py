from dataclasses import dataclass

from ..classification.schemas import ClassificationResult
from ..draft_generation import DraftGenerationResult
from ..draft_safety import DraftSafetyOutcome, DraftSafetyResult
from ..schemas import LLMUsage
from ..sentiment_urgency.schemas import SentimentUrgencyResult
from .errors import WorkflowFailure, WorkflowStage


@dataclass(frozen=True, slots=True)
class StageExecution:
    stage: WorkflowStage
    duration_ms: int
    prompt_version: str | None = None
    provider: str | None = None
    model: str | None = None
    usage: LLMUsage | None = None
    provider_request_id: str | None = None
    failure: WorkflowFailure | None = None
    retryable: bool = False


@dataclass(frozen=True, slots=True)
class DraftStageMetadata:
    prompt_version: str
    provider: str
    model: str | None
    usage: LLMUsage | None
    provider_request_id: str | None
    finish_reason: str | None


@dataclass(frozen=True, slots=True)
class AIWorkflowResult:
    classification: ClassificationResult
    sentiment_urgency: SentimentUrgencyResult
    draft_metadata: DraftStageMetadata | None
    safety: DraftSafetyResult | None
    draft: DraftGenerationResult | None

    @property
    def outcome(self) -> DraftSafetyOutcome | None:
        return self.safety.outcome if self.safety is not None else None
