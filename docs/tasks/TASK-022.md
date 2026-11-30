# TASK-022 — AI Analysis Panel

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 4 — Frontend |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-005, TASK-014, TASK-016, TASK-019, TASK-021 |
| Related documents | [Analysis API](../api/endpoints.md#analyze-a-customer-message), [AI workflow](../architecture/ai-pipeline.md), [authentication](../architecture/authentication.md), [conversation detail](TASK-021.md) |

## Context

The conversation detail page displays messages but does not start or show AI analysis. Django already accepts an authorized analysis request for an eligible customer-authored message and processes it asynchronously through a persisted job. Successful jobs expose saved classification, sentiment, urgency, and a pending draft; failed jobs expose only a safe error code. Safety finding details and candidate text are not part of the job response. This task presents analysis status and labels without replacing backend authorization or human review.

## Objective

Let an authorized support user request analysis for a customer message and follow the existing job to its terminal result in the conversation detail page.

## Mandatory Scope

- Add an analysis action for eligible customer-authored messages in the detail view.
- Submit through the existing CSRF-protected analysis endpoint and poll its existing job endpoint.
- Present queued/running, succeeded, and failed states, plus available analysis and safety findings.
- Handle existing-analysis responses without creating another job.
- Keep the panel read-only with respect to messages and drafts.

## Optional Improvements

- A bounded, visibility-aware polling schedule may reduce unnecessary requests if it preserves predictable completion and recovery behavior.

## Out of Scope

- Draft editing or approval (TASK-023), broad accessibility remediation (TASK-024), backend changes, real-time transport, server-side job cancellation, reanalysis policy changes, and provider/model selection.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Offer analysis only for messages whose displayed sender is `customer`; do not offer it for agent or system messages. The backend remains authoritative for eligibility. |
| FR-02 | Submit `POST /api/conversations/{conversationId}/messages/{messageId}/analysis/` with the existing session cookie, a freshly obtained CSRF token, and the documented empty JSON object or no body. |
| FR-03 | For an accepted `202` response, validate the job identifier/status and poll the nested job resource for the same conversation and message until a terminal status. Construct the polling URL from validated IDs; do not follow an arbitrary `Location` URL. |
| FR-04 | Display the returned category, sentiment, urgency, and whether a pending draft was created. For a `draft_withheld` failure, display a fixed safe explanation that no draft is available; do not invent or expose safety findings, candidate text, or missing labels. |
| FR-05 | Handle `200` existing-analysis responses without polling a nonexistent job, and render the available persisted analysis. |
| FR-06 | Prevent duplicate submissions while a request is in flight or a job is queued/running. On navigation or unmount, stop polling and ignore stale responses. |
| FR-07 | Expose retry for recoverable network/server/poll failures without silently submitting a second job; distinguish safe job failure codes and offer an explicit new attempt only when the backend permits it. |
| FR-08 | Render sanitized loading, unauthorized/expired-session, invalid-response, not-found, provider/job failure, and retry states. A `403` is reconciled with `/api/auth/me/` before deciding whether the session expired or the account lacks access. |
| FR-09 | Do not edit or send messages, edit or review drafts, approve a result, or persist frontend-only analysis state as authoritative. |
| FR-10 | When an asynchronous job succeeds, notify the conversation view to refresh its scoped, read-only draft collection. Do not use another analysis POST to discover the persisted draft. |

## Technical Requirements

- Reuse `AuthPanel`, the conversation detail component, current auth/session helpers, and existing API routes. Preserve backend response and permission contracts.
- Validate response status, UUIDs, required job fields, allowed status/error-code values, nested analysis labels, and draft/safety fields before rendering. Ignore unknown extra fields unless the existing contract explicitly allows them.
- Use credentialed `cache: 'no-store'` fetches. Unsafe submission must use the existing CSRF bootstrap behavior. Polling is read-only and does not send a CSRF token.
- Use an `AbortController` or active-request guard for submission and polling when the message, route, job, or component changes. Ignore late responses, session-reconciliation outcomes, and callbacks after route changes or unmount. Do not poll after terminal state or after unmount.
- Bound polling frequency and duration. On exhaustion, preserve a safe recoverable status and allow the user to retry polling; do not claim the backend job failed if its persisted state is unknown.
- Keep customer text and raw provider/error details out of client logs and user-facing errors. No provider credentials or AI internals are exposed.
- Follow the API's semantics: successful workflows persist analysis and a pending human-review draft atomically; failed or safety-withheld jobs have no published draft. A passing safety result does not constitute human approval.

## Data Contracts

The submission and polling schemas are defined by the [analysis API reference](../api/endpoints.md#analyze-a-customer-message). The accepted job states are `queued`, `running`, `succeeded`, and `failed`. Accepted submissions return `202` and a job; a repeated request after completed analysis may return `200` with an existing `analysis` and `draft: null`. A successful poll includes saved analysis labels and draft metadata/text; the panel displays only draft availability, leaving text to TASK-023. A failed job has null result fields and a safe `error_code`; it does not expose safety findings. The UI must validate and display only fields defined by that contract.

## Edge Cases and Failure Behavior

- A stale response from a prior conversation or message must not alter the selected message's panel.
- A duplicate click while submission is pending is ignored or disabled. A lost submission response must not trigger automatic repeated POSTs; reconcile using a known returned job when available or ask the user to explicitly retry.
- A poll `404` or `403` is handled as a scoped resource/access failure and never triggers polling another URL. Reconcile `403` against the current session.
- A job that remains queued/running beyond the client polling window is shown as still processing/unknown with a manual poll retry; do not infer worker failure.
- Invalid JSON or unexpected enum/status values produce a sanitized invalid-response state and no partial successful result.
- A failed or withheld workflow must not show candidate draft text. The current API exposes only `draft_withheld`; use a fixed user-safe message and do not suggest that detailed findings are available.
- An existing analysis response without a job is rendered without polling; `draft: null` is shown as no available draft, not as a failed job.

## Acceptance Criteria

- [ ] Only customer-authored messages expose the analysis action, and backend authorization remains authoritative (FR-01, FR-02).
- [ ] Accepted jobs are polled through the existing scoped API, with valid state transitions and a bounded recoverable polling policy (FR-03, FR-06, FR-07).
- [ ] Existing-analysis and completed-job results display validated analysis and available safety information; withheld/failed results do not expose candidate text (FR-04, FR-05, FR-09).
- [ ] Expired session, permission denial, not-found, malformed response, network/server failure, poll timeout, and retry states are distinct and sanitized (FR-08).
- [ ] Duplicate submission and stale request behavior are tested; no automatic repeat POST occurs after an uncertain submission outcome.
- [x] Successful asynchronous jobs notify the conversation view to reload the persisted draft collection with GET; no second analysis POST is made (FR-10).
- [ ] No backend endpoint, model, migration, permission, message, or draft mutation is added.
- [ ] Frontend lint, typecheck, formatting, tests, and production build pass; relevant PostgreSQL analysis endpoint tests pass.
- [ ] Architecture, setup/testing documentation, roadmap, and progress tracker describe verified behavior.

## Test Plan

- Unit-test request construction, CSRF/cookie use, response parsing, exact status and label validation, and safe error mapping.
- Component-test eligible/ineligible messages, submit-once behavior, queued/running polling, success, existing-analysis response, failed/withheld results, bounded polling, manual retry, and terminal state.
- Test authorization and session reconciliation, 404, 5xx/network failures, malformed payloads, duplicate clicks, lost submission response, route/message change, unmount, and out-of-order poll responses.
- Assert no raw draft appears for failed or safety-withheld jobs, no unexpected write is made, and no API-provided URL is followed.
- Run frontend regressions and PostgreSQL analysis endpoint/permission tests.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Frontend quality and tests | `frontend/` | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run format:check`, `npm.cmd run test:run`, `npm.cmd run build` | All checks pass |
| Analysis API and permissions | `backend/` | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_message_analysis.py support/tests/test_api_permissions.py` | PostgreSQL tests pass |
| Django and schema checks | `backend/` | `python manage.py check`, `python manage.py makemigrations --check --dry-run` | Checks pass; no migration changes |

## Documentation

Update the [frontend architecture](../architecture/frontend.md), [API usage guidance](../api/endpoints.md) only if its existing contract is inaccurate, and [testing guide](../development/testing.md). Link verified behavior from the progress tracker.

## Dependencies and Follow-up Tasks

TASK-021 supplies the message detail UI. TASK-014 and TASK-016 supply the submission and asynchronous job contract. TASK-023 owns editing and review of persisted drafts. TASK-024 owns broader accessibility and usability work.

## Implementation Notes

The polling URL should be assembled from validated conversation, message, and job identifiers rather than trusting the response's `Location` header. Do not add a client-side state machine that can contradict the persisted job status.
