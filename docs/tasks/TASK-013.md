# TASK-013 — Implement AI Orchestration

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 3 — AI Workflow |
| Priority | Critical |
| Status | Completed |
| Dependencies | TASK-007 through TASK-012 |
| Related documents | [AI workflow](../architecture/ai-pipeline.md), [draft safety](TASK-012.md) |

## Context

Classification, sentiment and urgency, draft generation, and draft safety have independent contracts. A single workflow coordinates order, error handling, and draft eligibility.

## Objective

Produce typed analysis results and make a passing candidate available for human review.

## Scope

One synchronous in-memory workflow, injected stages or a shared configured client, stage metadata, and failure translation.

## Out of Scope

HTTP, persistence, queueing, draft review, and customer delivery. These integrations are separate tasks.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Run classification, sentiment and urgency, draft generation, and draft safety in that order. |
| FR-02 | Stop after a failed stage. Return a candidate only after a passing assessment. Return fixed finding summaries for flagged outcomes. |
| FR-03 | Preserve available provider metadata, including generation metadata for withheld candidates, and make at most four logical provider calls. |

## Technical Requirements

Validate the typed request before the first stage. Apply per-stage output caps within the configured client ceiling and use the adapter’s existing timeout and retry policy. Generation and safety receive separately supplied verified facts. Keep workflow failure details code-owned.

## Data Contracts

`AIWorkflow.run(DraftGenerationRequest, *, history=(), on_stage=None)` returns `AIWorkflowResult` with typed stage results, generation metadata, safety outcome, and optional draft. `AIWorkflowError` carries stage, failure category, and retryability. A passing draft still requires human review.

## Edge Cases and Failure Behavior

Unknown provider or stage failures become code-owned errors. When stage recording fails after a successful stage, the workflow stops with `internal`. If the stage itself failed, its normalized failure remains primary. Observer exceptions and withheld candidate text stay outside public failure details.

## Acceptance Criteria

- [x] Real stage composition follows the documented order and preserves metadata (FR-01, FR-03).
- [x] Failed stages and flagged candidates cannot produce a passing draft (FR-02).

## Test Plan

Use injected stage doubles and a scripted fake client. Cover stage order, invalid input and payloads, early termination, candidate withholding, sanitized observer failures, and call counts.

## Verification

From `backend/`, run `python -m pytest ai/tests/test_workflow.py`. See the [original verification](progress.md#task-013-verification) and [audit results](progress.md#task-012-through-task-018-audit).

## Documentation

[Workflow service](../../backend/ai/workflow/service.py), [result schema](../../backend/ai/workflow/schemas.py), and [architecture](../architecture/ai-pipeline.md).

## Dependencies and Follow-up Tasks

[TASK-014](TASK-014.md) added the HTTP boundary and [TASK-015](TASK-015.md) added history. [TASK-017](TASK-017.md) consumes stage observations. TASK-028 covers broader cost controls.

## Implementation Notes

The four calls have cumulative latency and can each incur bounded physical retries. The workflow has no repair or fallback loop.
