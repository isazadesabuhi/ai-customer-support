# TASK-018 — Add Draft Approval and Editing APIs

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 3 — AI Workflow |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-005, TASK-014, TASK-016 |
| Related documents | [Draft API](../api/endpoints.md#edit-and-review-a-draft), [role matrix](../architecture/authentication.md#roles-and-permissions) |

## Context

Analysis produces a pending draft for human review. Support staff need a way to edit it and an authorized reviewer must decide on the exact version inspected.

## Objective

Provide scoped editing and review with accountability and conflict detection.

## Scope

Paginated list and detail, pending draft edits, approval and rejection, reviewer attribution, and optimistic concurrency.

## Out of Scope

Frontend controls, regeneration, reopening, automatic rechecking of edits, and customer delivery.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | List and retrieve drafts only under their conversation and message for authorized staff. |
| FR-02 | Allow staff with the edit grant to change pending drafts using the exact last observed revision. |
| FR-03 | Allow reviewers with the review grant to finalize the exact pending revision once, with session-derived identity and a server timestamp. |

## Technical Requirements

Require Django session authentication, a support role, read grants, and CSRF for writes. Require the separate change or review grant per operation. Role provisioning gives managers the review grant by default. Lock the draft row before checking status and revision. Advance the timestamp token by at least one microsecond on every API mutation.

## Data Contracts

Under `/api/conversations/{conversation_id}/messages/{message_id}/drafts/`, GET lists newest first or reads one draft at `{draft_id}/`. PATCH takes `text` and `expected_updated_at`. POST to `{draft_id}/review/` takes `decision` (`approved` or `rejected`) and `expected_updated_at`. The API returns the updated draft with nullable review fields for pending records.

## Edge Cases and Failure Behavior

Reject malformed text or extra fields with `400`, insufficient grants or CSRF with `403`, mismatched IDs with `404`, and stale or finalized drafts with `409`. Text is nonblank and capped at 10,000 characters. Approval or rejection records the decision without a message write.

## Acceptance Criteria

- [x] Scoped reads and writes enforce grant plus parent authorization and CSRF (FR-01 through FR-03).
- [x] Stale revisions, clock repeats, concurrent review, and terminal states cannot authorize an invalid mutation (FR-02, FR-03).

## Test Plan

Use PostgreSQL for transaction and concurrency tests, including grant revocation, wrong parents, invalid JSON text, clock regression, stale approval after edit, and successful review through the public workflow.

## Verification

From `backend/`, run `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_draft_api.py support/tests/test_analysis_review_flow.py accounts/tests/test_roles.py`. See the [original verification](progress.md#task-018-verification) and [audit results](progress.md#task-012-through-task-018-audit).

## Documentation

[Draft views](../../backend/support/views.py), [request serializers](../../backend/support/serializers.py), and [permission provisioning](../../backend/accounts/roles.py).

## Dependencies and Follow-up Tasks

TASK-019 supplies frontend authentication for later UI work. TASK-023 consumes the draft editing and review contract.

## Implementation Notes

Clients must round-trip the exact timestamp, including microseconds. The reviewer is responsible for the edited text and must re-read after a conflict.
