from collections.abc import Callable
from dataclasses import dataclass, replace

from ai.configuration import LLMConfig
from ai.draft_generation import DraftGenerationRequest
from ai.draft_generation.errors import InvalidDraftGenerationInput
from ai.draft_safety import DraftSafetyOutcome
from ai.errors import LLMConfigurationError
from ai.knowledge_evidence import KnowledgeEvidence
from ai.schemas import valid_model
from ai.workflow import (
    AIWorkflowError,
    AIWorkflowResult,
    StageExecution,
    WorkflowFailure,
    WorkflowStage,
    get_ai_workflow,
)

from .conversation_context import load_conversation_history
from .models import AIAnalysis, DraftResponse, DraftStatus, Message, MessageSender


class InvalidAnalysisTarget(Exception):
    pass


class AnalysisTargetChanged(Exception):
    pass


class AnalysisDraftWithheld(Exception):
    pass


@dataclass(frozen=True, slots=True)
class MessageAnalysisResult:
    analysis: AIAnalysis
    draft: DraftResponse | None = None


@dataclass(frozen=True, slots=True)
class InferredAnalysis:
    result: AIWorkflowResult
    model_name: str


def validate_analysis_target(message: Message) -> DraftGenerationRequest:
    if message.sender != MessageSender.CUSTOMER:
        raise InvalidAnalysisTarget

    try:
        return DraftGenerationRequest(customer_message=message.content)
    except InvalidDraftGenerationInput:
        raise InvalidAnalysisTarget from None


def infer_message_analysis(
    message: Message,
    *,
    on_stage: Callable[[StageExecution], None],
    evidence: KnowledgeEvidence = (),
) -> InferredAnalysis:
    request = validate_analysis_target(message)
    if evidence:
        request = replace(request, evidence=evidence)
    try:
        config = LLMConfig.from_environment()
    except LLMConfigurationError:
        raise AIWorkflowError(
            WorkflowStage.CONFIGURATION, WorkflowFailure.CONFIGURATION
        ) from None

    history = load_conversation_history(message)
    workflow = get_ai_workflow(config)
    result = workflow.run(request, history=history, on_stage=on_stage)
    returned_model = result.classification.model
    model_name = returned_model if valid_model(returned_model) else config.model
    return InferredAnalysis(result, model_name)


def save_message_analysis(
    snapshot: Message,
    current: Message,
    inferred: InferredAnalysis,
    *,
    evidence: KnowledgeEvidence = (),
) -> MessageAnalysisResult:
    """Save the pair in the caller's transaction with the current message locked."""
    if (
        current.sender != MessageSender.CUSTOMER
        or current.content != snapshot.content
        or current.created_at != snapshot.created_at
    ):
        raise AnalysisTargetChanged

    existing = AIAnalysis.objects.filter(message_id=current.pk).first()
    if existing is not None:
        return MessageAnalysisResult(analysis=existing)

    result = inferred.result
    if result.outcome is not DraftSafetyOutcome.PASS:
        raise AnalysisDraftWithheld
    if result.draft is None:
        raise AIWorkflowError(
            WorkflowStage.DRAFT_GENERATION, WorkflowFailure.INVALID_OUTPUT
        )

    analysis = AIAnalysis(
        message=current,
        category=result.classification.category,
        sentiment=result.sentiment_urgency.sentiment,
        urgency=result.sentiment_urgency.urgency,
        model_name=inferred.model_name,
    )
    draft = DraftResponse(
        message=current,
        content=result.draft.draft_text,
        status=DraftStatus.PENDING,
        source_references=[
            {"document_id": str(passage.document_id), "position": passage.position}
            for passage in evidence
        ],
    )
    analysis.full_clean()
    analysis.save(force_insert=True)
    draft.full_clean()
    draft.save(force_insert=True)
    return MessageAnalysisResult(analysis=analysis, draft=draft)
