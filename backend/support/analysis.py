from dataclasses import dataclass

from django.db import transaction

from ai.configuration import LLMConfig
from ai.draft_generation import DraftGenerationRequest
from ai.draft_generation.errors import InvalidDraftGenerationInput
from ai.draft_safety import DraftSafetyOutcome
from ai.errors import LLMConfigurationError
from ai.schemas import valid_model
from ai.workflow import AIWorkflowError, WorkflowFailure, WorkflowStage, get_ai_workflow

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


def analyze_message(message: Message) -> MessageAnalysisResult:
    """Analyze an authorized message and save successful results as one pair."""
    if message.sender != MessageSender.CUSTOMER:
        raise InvalidAnalysisTarget

    existing = AIAnalysis.objects.filter(message_id=message.pk).first()
    if existing is not None:
        return MessageAnalysisResult(analysis=existing)

    try:
        request = DraftGenerationRequest(customer_message=message.content)
    except InvalidDraftGenerationInput:
        raise InvalidAnalysisTarget from None
    try:
        config = LLMConfig.from_environment()
    except LLMConfigurationError:
        raise AIWorkflowError(
            WorkflowStage.CONFIGURATION, WorkflowFailure.CONFIGURATION
        ) from None

    history = load_conversation_history(message)
    workflow = get_ai_workflow(config)
    result = (
        workflow.run(request, history=history) if history else workflow.run(request)
    )
    if result.outcome is not DraftSafetyOutcome.PASS:
        raise AnalysisDraftWithheld
    if result.draft is None:
        raise AIWorkflowError(
            WorkflowStage.DRAFT_GENERATION, WorkflowFailure.INVALID_OUTPUT
        )

    returned_model = result.classification.model
    model_name = returned_model if valid_model(returned_model) else config.model

    with transaction.atomic():
        current = Message.objects.select_for_update().get(
            pk=message.pk, conversation_id=message.conversation_id
        )
        if (
            current.sender != MessageSender.CUSTOMER
            or current.content != message.content
            or current.created_at != message.created_at
        ):
            raise AnalysisTargetChanged

        existing = AIAnalysis.objects.filter(message_id=current.pk).first()
        if existing is not None:
            return MessageAnalysisResult(analysis=existing)

        analysis = AIAnalysis(
            message=current,
            category=result.classification.category,
            sentiment=result.sentiment_urgency.sentiment,
            urgency=result.sentiment_urgency.urgency,
            model_name=model_name,
        )
        draft = DraftResponse(
            message=current, content=result.draft.draft_text, status=DraftStatus.PENDING
        )
        analysis.full_clean()
        analysis.save(force_insert=True)
        draft.full_clean()
        draft.save(force_insert=True)
    return MessageAnalysisResult(analysis=analysis, draft=draft)
