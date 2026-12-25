from enum import StrEnum


class WorkflowStage(StrEnum):
    REQUEST = "request"
    CONFIGURATION = "configuration"
    LANGUAGE_DETECTION = "language_detection"
    CLASSIFICATION = "classification"
    SENTIMENT_URGENCY = "sentiment_urgency"
    DRAFT_GENERATION = "draft_generation"
    DRAFT_SAFETY = "draft_safety"


class WorkflowFailure(StrEnum):
    INVALID_INPUT = "invalid_input"
    CONFIGURATION = "configuration"
    INVALID_OUTPUT = "invalid_output"
    TIMEOUT = "timeout"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    INTERNAL = "internal"


class AIWorkflowError(Exception):
    """A failed stage described exclusively by code-owned values."""

    def __init__(
        self,
        stage: WorkflowStage,
        failure: WorkflowFailure,
        *,
        retryable: bool = False,
    ):
        self.stage = stage
        self.failure = failure
        self.retryable = retryable
        super().__init__(f"AI workflow failed at {stage.value} ({failure.value}).")
