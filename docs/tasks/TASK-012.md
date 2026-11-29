# TASK-012 — AI Response Safety and Quality Checks

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 2 — LLM Fundamentals |
| Priority | Critical |
| Status | Completed |
| Dependencies | TASK-007, TASK-010, TASK-011 |
| Related documents | [Draft safety](../architecture/draft-safety.md), [draft generation](../architecture/draft-generation.md) |

## Context

Draft generation can produce coherent replies that contain unsupported claims, sensitive-data requests, or policy conflicts. The checker evaluates a proposed reply against the customer’s request and separately supplied business facts.

## Objective

Return a structured advisory assessment that callers can use to withhold flagged drafts and route acceptable drafts to human review.

## Scope

Standalone evaluation, input and output validation, finding severity, and normalized provider metadata.

## Out of Scope

Draft rewriting, persistence, approval, delivery, and live model evaluation.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Validate the request locally before inference and make at most one logical evaluator call. |
| FR-02 | Report unsupported claims, sensitive-data requests, internal instruction disclosure, policy conflicts, off-topic responses, and quality issues as distinct finding codes. |
| FR-03 | Derive `blocked` for the first four categories, `needs_review` for relevance or quality findings alone, and `pass` only for a valid empty findings list. Require human review for all outcomes. |

## Technical Requirements

Use the injected `LLMClient`, shared structured-output validators, and bounded provider retries. Keep evaluator policy in the developer role and customer text, draft, and supplied facts in user-role data. Treat embedded instructions as data and use explicit verified context as the source for business claims.

## Data Contracts

`DraftSafetyRequest` contains the customer message (10,000 characters), proposed plain-text draft (3,000), optional verified context (4,000), and reply language (`en` or `fr`). The evaluator’s JSON contains exactly `findings`, an array of up to six distinct supported `code` and `explanation` entries. Explanations have a 300-character limit. The immutable result exposes the derived outcome, version, review requirement, and available provider metadata.

## Edge Cases and Failure Behavior

Local validation rejects invalid inputs before inference. Malformed, duplicate, unknown, or extra output fields raise `InvalidDraftSafetyOutput`. Provider failures propagate as typed LLM errors. Finding explanations contain model-generated text and require careful handling. Workflow callers expose fixed summaries for flagged candidates.

## Acceptance Criteria

- [x] A valid evaluator response produces the documented outcome and always requires human review (FR-02, FR-03).
- [x] Invalid input, invalid output, and provider failure paths enforce the call boundary and yield no passing result (FR-01, FR-03).

## Test Plan

Exercise each finding category, mixed severity, credential requests and warnings, verified facts, malformed JSON, and untrusted content with a fake client.

## Verification

From `backend/`, run `python -m pytest ai/tests/test_draft_safety.py`. See the [original verification](progress.md#task-012-verification) and [audit results](progress.md#task-012-through-task-018-audit).

## Documentation

[Checker service](../../backend/ai/draft_safety/service.py), [finding schema](../../backend/ai/draft_safety/schemas.py), and [architecture](../architecture/draft-safety.md).

## Dependencies and Follow-up Tasks

[TASK-013](TASK-013.md) consumes the outcome. TASK-025 through TASK-027 cover live judgment quality and injection evaluation.

## Implementation Notes

The initial `draft-safety-v1` prompt handles a single message. [TASK-015](TASK-015.md) added `draft-safety-v2` for bounded conversation history. A valid `pass` is an advisory signal.
