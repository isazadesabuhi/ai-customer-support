# TASK-015 — Add Conversation Context

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 3 — AI Workflow |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-004, TASK-005, TASK-010 through TASK-014 |
| Related documents | [Conversation history](../architecture/ai-pipeline.md#conversation-history), [analysis endpoint](TASK-014.md) |

## Context

A single message can refer to details discussed earlier. Conversation history can resolve references while the target and verified business facts remain distinct.

## Objective

Give every analysis stage the same bounded chronological history from the target conversation.

## Scope

Selection of earlier customer and agent messages, typed history validation, and context-aware prompt versions.

## Out of Scope

Other conversations, system messages, customer profiles, history summarization, business fact retrieval, and changes to public API payloads.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Read at most six eligible earlier turns in one bounded query and keep the most recent whole-turn suffix of at most 4,000 characters. |
| FR-02 | Use `(created_at, id)` as the strict ordering key, exclude the target and later turns, and send the retained turns oldest first. |
| FR-03 | Supply history as untrusted user-role data to all four stages. Use original single-message behavior when history is empty. |

## Technical Requirements

Scope by the authorized target’s conversation and use the existing message index. Read only sender and content. Keep developer instructions and explicit verified context separate from quoted customer and agent turns. Reject malformed direct caller history before invoking a model.

## Data Contracts

`ConversationHistory` is an immutable tuple of `ConversationTurn(sender, content)`. Sender is `customer` or `agent`. Context-aware prompts use separate `customer_message` and `conversation_history` fields. The four v2 versions are documented in the [prompt table](../architecture/ai-pipeline.md#conversation-history).

## Edge Cases and Failure Behavior

An oversized turn stops the suffix. An oversized newest turn yields empty history. Both happen without truncation. Replay avoids loading history. The worker rechecks target text, timestamp, and eligibility before publishing.

## Acceptance Criteria

- [x] Same-conversation selection and both bounds hold for timestamp ties, Unicode, and oversized turns (FR-01, FR-02).
- [x] All stages receive the same user-role history and empty history preserves v1 behavior (FR-03).

## Test Plan

Verify query count and selected columns, ordering ties, oversized and non-English turns, malformed direct history, input role separation, and changed targets.

## Verification

From `backend/`, run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_conversation_context.py`. See the [original verification](progress.md#task-015-verification) and [audit results](progress.md#task-012-through-task-018-audit).

## Documentation

[History selection](../../backend/support/conversation_context.py), [typed history](../../backend/ai/conversation_context.py), and [workflow integration](../../backend/ai/workflow/service.py).

## Dependencies and Follow-up Tasks

[TASK-016](TASK-016.md) moved history loading into the worker. TASK-025 through TASK-027 cover quality and injection evaluation.

## Implementation Notes

History forwards original turn bodies. The character budget excludes JSON framing and the suffix can omit relevant older turns.
