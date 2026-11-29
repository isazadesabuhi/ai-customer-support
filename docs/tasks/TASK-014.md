# TASK-014 — Create the AI Analysis Endpoint

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 3 — AI Workflow |
| Priority | Critical |
| Status | Completed |
| Dependencies | TASK-002 through TASK-005, TASK-010 through TASK-013 |
| Related documents | [Analysis API](../api/endpoints.md#analyze-a-customer-message), [AI workflow](../architecture/ai-pipeline.md#endpoint-and-persistence) |

## Context

TASK-014 first made an in-memory workflow available over authenticated HTTP and persisted successful results. A synchronous request returned `201` when it created an analysis and draft. [TASK-016](TASK-016.md) moved fresh inference to a worker and replaced that response with job acceptance and polling.

## Objective

Let authorized support staff request analysis for a stored customer message and safely retrieve persisted results.

## Scope

Scoped submission, role and model grants, CSRF, customer-message eligibility, one successful analysis, and atomic publication of its pending draft.

## Out of Scope

Analysis of client-supplied text, automatic approval or delivery, and the polling and worker lifecycle specified in TASK-016.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Authorize submission and scope the message to the supplied conversation before enqueueing or replaying. |
| FR-02 | Accept an omitted body or an empty JSON object. Analyze persisted customer-authored messages using server-selected inputs. |
| FR-03 | Publish at most one analysis per message. A successful fresh job publishes its analysis and pending draft together. A replay returns the existing analysis without inference. |

## Technical Requirements

Require an active support role or active superuser, conversation and message read grants, analysis and draft add/read grants, and session CSRF proof. Recheck the target’s sender, content, and ordering timestamp under a row lock before persisting. Keep raw prompts, provider details, and stage observations outside HTTP responses.

## Data Contracts

`POST /api/conversations/{conversation_id}/messages/{message_id}/analysis/` returns `202` and a polling `Location` for an accepted or active job. An existing analysis returns `200` with `analysis` and `draft: null`. See TASK-016 for the current job response. Successful analysis stores normalized labels, a valid model identifier, null confidence, and a blank reason.

## Edge Cases and Failure Behavior

Invalid input or sender returns `400`, missing grants or CSRF returns `403`, mismatched targets return `404`, and unsupported media returns `415`. In the asynchronous contract, stale targets, provider failures, and withheld drafts produce safe job error codes with no artifact pair.

## Acceptance Criteria

- [x] Role, permission, parent scoping, CSRF, and body validation protect submission (FR-01, FR-02).
- [x] Replays, concurrent submissions, and transactional rollback preserve a single successful pair (FR-03).

## Test Plan

Use authorized and unauthorized sessions, revoked grants, cross-parent IDs, malformed input, existing results, target changes during inference, and injected write failures on isolated PostgreSQL.

## Verification

From `backend/`, run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py`. See the [original verification](progress.md#task-014-verification) and [audit results](progress.md#task-012-through-task-018-audit).

## Documentation

[Submission view](../../backend/support/views.py), [analysis persistence](../../backend/support/analysis.py), and [API error and response contract](../api/endpoints.md#analyze-a-customer-message).

## Dependencies and Follow-up Tasks

[TASK-015](TASK-015.md) supplies bounded earlier turns. [TASK-016](TASK-016.md) defines the current asynchronous request lifecycle.

## Implementation Notes

The one-to-one `AIAnalysis.message` relation protects result uniqueness. TASK-016 also deduplicates active submissions before inference.
