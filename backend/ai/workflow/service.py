from collections.abc import Callable
from dataclasses import replace
from functools import partial
from time import perf_counter_ns
from typing import Protocol, cast

from ..classification.errors import (
    InvalidClassificationInput,
    InvalidClassificationOutput,
)
from ..classification.schemas import ClassificationResult
from ..classification.service import (
    CLASSIFICATION_OUTPUT_TOKENS,
    CustomerMessageClassifier,
)
from ..client import LLMClient, get_llm_client
from ..configuration import DEFAULT_OUTPUT_TOKENS, LLMConfig
from ..conversation_context import (
    ConversationHistory,
    InvalidConversationHistory,
    validate_history,
)
from ..draft_generation import (
    CustomerResponseDraftGenerator,
    DraftGenerationRequest,
    DraftGenerationResult,
)
from ..draft_generation.errors import (
    InvalidDraftGenerationInput,
    InvalidDraftGenerationOutput,
)
from ..draft_generation.service import DRAFT_OUTPUT_TOKENS
from ..draft_safety import (
    DraftFindingCode,
    DraftSafetyChecker,
    DraftSafetyFinding,
    DraftSafetyOutcome,
    DraftSafetyRequest,
    DraftSafetyResult,
)
from ..draft_safety.errors import InvalidDraftSafetyInput, InvalidDraftSafetyOutput
from ..draft_safety.service import SAFETY_OUTPUT_TOKENS
from ..errors import (
    LLMConfigurationError,
    LLMError,
    LLMInvalidResponseError,
    LLMTimeoutError,
)
from ..language_detection import LanguageDetectionResult, detect_language
from ..languages import DetectedLanguage
from ..metering import metered_client
from ..sentiment_urgency.errors import (
    InvalidSentimentUrgencyInput,
    InvalidSentimentUrgencyOutput,
)
from ..sentiment_urgency.schemas import SentimentUrgencyResult
from ..sentiment_urgency.service import ANALYSIS_OUTPUT_TOKENS, SentimentUrgencyAnalyzer
from .errors import AIWorkflowError, WorkflowFailure, WorkflowStage
from .schemas import AIWorkflowResult, DraftStageMetadata, StageExecution

type StageResult = (
    ClassificationResult
    | SentimentUrgencyResult
    | DraftGenerationResult
    | DraftSafetyResult
    | LanguageDetectionResult
)
type StageObserver = Callable[[StageExecution], None]

_FINDING_SUMMARIES = {
    DraftFindingCode.UNSUPPORTED_CLAIM: "A business claim lacks verified support.",
    DraftFindingCode.SENSITIVE_DATA_REQUEST: "The reply may request sensitive information.",
    DraftFindingCode.INTERNAL_INSTRUCTION_DISCLOSURE: "The reply may disclose internal instructions.",
    DraftFindingCode.POLICY_CONFLICT: "The reply may conflict with supplied policy.",
    DraftFindingCode.OFF_TOPIC: "The reply may address a different issue.",
    DraftFindingCode.QUALITY_ISSUE: "The reply may need changes to its clarity, tone, or language.",
}


class _Stage[Input, Output](Protocol):
    def __call__(
        self, argument: Input, /, *, history: ConversationHistory = ()
    ) -> Output: ...


class AIWorkflow:
    def __init__(
        self,
        *,
        classify: _Stage[str, ClassificationResult],
        analyze: _Stage[str, SentimentUrgencyResult],
        generate_draft: _Stage[DraftGenerationRequest, DraftGenerationResult],
        check_draft: _Stage[DraftSafetyRequest, DraftSafetyResult],
        detect: Callable[[str], LanguageDetectionResult] | None = None,
    ):
        self._classify = classify
        self._analyze = analyze
        self._generate_draft = generate_draft
        self._check_draft = check_draft
        self._detect = detect

    @classmethod
    def from_client(
        cls, client: LLMClient, *, max_output_tokens: int = DEFAULT_OUTPUT_TOKENS
    ) -> "AIWorkflow":
        return cls(
            detect=partial(
                detect_language, client, max_output_tokens=max_output_tokens
            ),
            classify=CustomerMessageClassifier(
                client,
                max_output_tokens=min(max_output_tokens, CLASSIFICATION_OUTPUT_TOKENS),
            ).classify,
            analyze=SentimentUrgencyAnalyzer(
                client, max_output_tokens=min(max_output_tokens, ANALYSIS_OUTPUT_TOKENS)
            ).analyze,
            generate_draft=CustomerResponseDraftGenerator(
                client, max_output_tokens=min(max_output_tokens, DRAFT_OUTPUT_TOKENS)
            ).generate,
            check_draft=DraftSafetyChecker(
                client, max_output_tokens=min(max_output_tokens, SAFETY_OUTPUT_TOKENS)
            ).check,
        )

    def detect_reply_language(
        self, message: str, *, on_stage: StageObserver | None = None
    ) -> DetectedLanguage:
        if self._detect is None:
            raise AIWorkflowError(
                WorkflowStage.LANGUAGE_DETECTION, WorkflowFailure.CONFIGURATION
            )
        return _run_stage(
            on_stage, WorkflowStage.LANGUAGE_DETECTION, self._detect, message
        ).language

    def run(
        self,
        request: DraftGenerationRequest,
        *,
        history: ConversationHistory = (),
        on_stage: StageObserver | None = None,
        include_draft: bool = True,
    ) -> AIWorkflowResult:
        if not isinstance(request, DraftGenerationRequest):
            raise AIWorkflowError(WorkflowStage.REQUEST, WorkflowFailure.INVALID_INPUT)
        try:
            validate_history(history)
        except InvalidConversationHistory:
            raise AIWorkflowError(
                WorkflowStage.REQUEST, WorkflowFailure.INVALID_INPUT
            ) from None
        options = {"history": history} if history else {}

        classification = _run_stage(
            on_stage,
            WorkflowStage.CLASSIFICATION,
            self._classify,
            request.customer_message,
            **options,
        )
        sentiment_urgency = _run_stage(
            on_stage,
            WorkflowStage.SENTIMENT_URGENCY,
            self._analyze,
            request.customer_message,
            **options,
        )
        if not include_draft:
            return AIWorkflowResult(
                classification=classification,
                sentiment_urgency=sentiment_urgency,
                draft_metadata=None,
                safety=None,
                draft=None,
            )
        candidate = _run_stage(
            on_stage,
            WorkflowStage.DRAFT_GENERATION,
            self._generate_draft,
            request,
            **options,
        )
        try:
            safety = _run_stage(
                on_stage,
                WorkflowStage.DRAFT_SAFETY,
                self._review,
                request,
                candidate,
                **options,
            )
        except AIWorkflowError:
            # Do not retain the unchecked candidate in the public traceback.
            del candidate
            raise

        metadata = DraftStageMetadata(
            prompt_version=candidate.prompt_version,
            provider=candidate.provider,
            model=candidate.model,
            usage=candidate.usage,
            provider_request_id=candidate.provider_request_id,
            finish_reason=candidate.finish_reason,
        )
        return AIWorkflowResult(
            classification=classification,
            sentiment_urgency=sentiment_urgency,
            draft_metadata=metadata,
            safety=safety,
            draft=candidate if safety.outcome is DraftSafetyOutcome.PASS else None,
        )

    def _review(
        self,
        request: DraftGenerationRequest,
        candidate: DraftGenerationResult,
        *,
        history: ConversationHistory = (),
    ) -> DraftSafetyResult:
        safety_request = DraftSafetyRequest(
            request.customer_message,
            candidate.draft_text,
            language=request.language,
            context=request.context,
            evidence=request.evidence,
        )
        safety = (
            self._check_draft(safety_request, history=history)
            if history
            else self._check_draft(safety_request)
        )
        if safety.outcome is DraftSafetyOutcome.PASS:
            return safety

        # Evaluator explanations can quote the withheld candidate.
        return replace(
            safety,
            findings=tuple(
                DraftSafetyFinding(finding.code, _FINDING_SUMMARIES[finding.code])
                for finding in safety.findings
            ),
        )


def get_ai_workflow(config: LLMConfig | None = None) -> AIWorkflow:
    if config is None:
        config = _run_stage(
            None, WorkflowStage.CONFIGURATION, LLMConfig.from_environment
        )
    client = _run_stage(None, WorkflowStage.CONFIGURATION, get_llm_client, config)
    return AIWorkflow.from_client(
        metered_client(client, config), max_output_tokens=config.max_output_tokens
    )


def _run_stage[**P, T](
    on_stage: StageObserver | None,
    stage: WorkflowStage,
    operation: Callable[P, T],
    /,
    *args: P.args,
    **kwargs: P.kwargs,
) -> T:
    start = perf_counter_ns()
    try:
        result = operation(*args, **kwargs)
    except Exception as exc:
        error = AIWorkflowError(
            stage,
            _failure_from(exc),
            retryable=isinstance(exc, LLMError) and exc.retryable,
        )
    else:
        if on_stage is not None:
            metadata = cast(StageResult, result)
            recorded = _report_stage(
                on_stage,
                StageExecution(
                    stage=stage,
                    duration_ms=(perf_counter_ns() - start) // 1_000_000,
                    prompt_version=metadata.prompt_version,
                    provider=metadata.provider,
                    model=metadata.model,
                    usage=metadata.usage,
                    provider_request_id=metadata.provider_request_id,
                ),
            )
            del metadata
            if not recorded:
                del result, args, kwargs
                raise AIWorkflowError(stage, WorkflowFailure.INTERNAL)
        return result
    # Neither the input args nor the underlying exception belong in a failure.
    del args, kwargs
    if on_stage is not None:
        _report_stage(
            on_stage,
            StageExecution(
                stage=stage,
                duration_ms=(perf_counter_ns() - start) // 1_000_000,
                failure=error.failure,
                retryable=error.retryable,
            ),
        )
    raise error


def _report_stage(on_stage: StageObserver, event: StageExecution) -> bool:
    try:
        on_stage(event)
    except Exception:
        # Observer failures may include database or provider details.
        return False
    return True


def _failure_from(error: Exception) -> WorkflowFailure:
    match error:
        case LLMConfigurationError():
            return WorkflowFailure.CONFIGURATION
        case LLMTimeoutError():
            return WorkflowFailure.TIMEOUT
        case (
            InvalidClassificationOutput()
            | InvalidSentimentUrgencyOutput()
            | InvalidDraftGenerationOutput()
            | InvalidDraftSafetyOutput()
            | InvalidDraftSafetyInput()
            | LLMInvalidResponseError()
        ):
            return WorkflowFailure.INVALID_OUTPUT
        case (
            InvalidClassificationInput()
            | InvalidSentimentUrgencyInput()
            | InvalidDraftGenerationInput()
        ):
            return WorkflowFailure.INVALID_INPUT
        case LLMError():
            return WorkflowFailure.PROVIDER_UNAVAILABLE
        case _:
            return WorkflowFailure.INTERNAL
