import json
from dataclasses import FrozenInstanceError

import pytest

from ai.classification.prompts import build_classification_messages
from ai.classification.service import CustomerMessageClassifier
from ai.conversation_context import (
    ConversationTurn,
    InvalidConversationHistory,
    history_fields,
)
from ai.draft_generation import CustomerResponseDraftGenerator, DraftGenerationRequest
from ai.draft_generation.prompts import build_draft_messages
from ai.draft_safety import DraftSafetyChecker, DraftSafetyRequest
from ai.draft_safety.prompts import build_safety_messages
from ai.schemas import LLMResponse
from ai.sentiment_urgency.prompts import build_sentiment_urgency_messages
from ai.sentiment_urgency.service import SentimentUrgencyAnalyzer
from ai.testing import FakeLLMClient

MESSAGE = "Où est mon remboursement ?"
DRAFT = "Merci, pourriez-vous confirmer le numéro de commande ?"


@pytest.mark.parametrize(
    "sender, content",
    [
        ("system", "previous"),
        ("developer", "previous"),
        ([], "previous"),
        (None, "previous"),
        ("customer", None),
        ("customer", " "),
        ("agent", chr(0xD800)),
    ],
)
def test_turn_accepts_only_eligible_senders_and_unicode_text(sender, content):
    with pytest.raises(InvalidConversationHistory):
        ConversationTurn(sender, content)


def test_exact_bounds_preserve_whitespace_unicode_and_immutability():
    first = ConversationTurn("customer", " é\n" + "x" * 3_992)
    last = ConversationTurn("agent", "界")
    turns = (first, last, last, last, last, last)
    assert sum(len(turn.content) for turn in turns) == 4_000
    assert history_fields(turns) == {
        "conversation_history": [
            {"sender": turn.sender, "content": turn.content} for turn in turns
        ]
    }
    with pytest.raises(FrozenInstanceError):
        first.content = "changed"
    assert first.content not in repr(first)


@pytest.mark.parametrize(
    "build, argument, expects_json",
    [
        (build_classification_messages, MESSAGE, False),
        (build_sentiment_urgency_messages, MESSAGE, False),
        (build_draft_messages, DraftGenerationRequest(MESSAGE, language="fr"), True),
        (
            build_safety_messages,
            DraftSafetyRequest(MESSAGE, DRAFT, language="fr"),
            True,
        ),
    ],
)
def test_explicit_empty_history_keeps_the_prompt_contract(
    build, argument, expects_json
):
    developer, user = build(argument, history=())
    assert (developer, user) == build(argument)
    assert (developer.role, user.role) == ("developer", "user")
    if expects_json:
        payload = json.loads(user.content)
        assert payload["customer_message"] == MESSAGE
        assert "conversation_history" not in payload
    else:
        assert user.content == MESSAGE


@pytest.mark.parametrize(
    "factory, operation, argument",
    [
        (CustomerMessageClassifier, "classify", MESSAGE),
        (SentimentUrgencyAnalyzer, "analyze", MESSAGE),
        (CustomerResponseDraftGenerator, "generate", DraftGenerationRequest(MESSAGE)),
        (DraftSafetyChecker, "check", DraftSafetyRequest(MESSAGE, DRAFT)),
    ],
)
def test_direct_stages_validate_history_before_model_call(factory, operation, argument):
    client = FakeLLMClient(LLMResponse("{}", "fake", None))
    with pytest.raises(InvalidConversationHistory):
        getattr(factory(client), operation)(argument, history=[])
    assert client.calls == []
