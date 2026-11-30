# TASK-023 — AI Draft Editor

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 4 — Frontend |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-005, TASK-018, TASK-019, TASK-021, TASK-022 |
| Related documents | [Draft API](../api/endpoints.md#edit-and-review-a-draft), [role matrix](../architecture/authentication.md#roles-and-permissions), [AI workflow](../architecture/ai-pipeline.md#human-review) |

## Context

The asynchronous analysis workflow may persist a pending draft after automated safety checks. The backend already provides scoped draft read, edit, approval, and rejection endpoints. Edits and review decisions use an exact `updated_at` revision, and review requires a separate permission grant. The frontend currently has no draft review UI.

## Objective

Let support agents inspect and edit pending AI drafts and let users with the review permission approve or reject the exact version they reviewed, without sending customer communications.

## Mandatory Scope

- Display a draft associated with the selected conversation message using the existing nested draft API.
- Edit pending draft text and save using optimistic concurrency.
- Expose approve/reject controls only when the authenticated profile includes the review grant.
- Show pending, approved, and rejected state with reviewer/timestamp details supplied by the API.
- Keep all changes and decisions within the currently authorized conversation and message.

## Optional Improvements

- Warn before navigating away from unsaved edits if the warning is reliable and keyboard accessible.

## Out of Scope

- Sending or publishing a draft, generating a replacement, editing analysis labels, new backend endpoints, broad accessibility remediation (TASK-024), and automated rechecking of edited text by an LLM.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Load the relevant draft through the scoped existing API and show its text, status, review-required indicator, and supported timestamps. Do not show a draft from another message or conversation. |
| FR-02 | Users with draft edit access can edit only pending draft text. The editor rejects whitespace-only values and more than 10,000 characters before submission, while the server remains authoritative. |
| FR-03 | Save changes with `PATCH` containing `text` and the exact observed `updated_at` as `expected_updated_at`. Replace the local revision only with a validated server response. |
| FR-04 | Users may approve or reject only when their current authenticated permissions include `support.review_draftresponse`. Each decision requires an explicit action on the displayed revision and sends `decision` plus exact `expected_updated_at`. |
| FR-05 | Successful approval/rejection displays the server-confirmed terminal status, reviewer, and timestamp; no message is created or sent. Terminal drafts are read-only. |
| FR-06 | On `409` stale/finalized responses, retain no false success state, disable decision until current state is reloaded, and explain that the draft changed. A refreshed terminal draft cannot be edited or reviewed again. |
| FR-07 | Handle loading, empty collection, unauthorized/session-expired, not-found, validation, service/network, malformed response, and conflict states with safe recovery actions. |
| FR-08 | Prevent duplicate saves or review decisions while a request is pending. After an uncertain network result, reload server state before retrying a terminal decision. |
| FR-09 | Render draft text as text only and never call a send-message endpoint. |
| FR-10 | If a reviewer can also edit, disable approval and rejection while the editor differs from the persisted revision. Require an explicit Save or Discard action before review can proceed. |
| FR-11 | On conversation-page load, retrieve existing drafts through the authorized read-only draft endpoint; do not require an analysis POST to rediscover a persisted draft. |
| FR-12 | Refresh the read-only draft collection when the associated asynchronous analysis reports success, so a newly persisted draft appears without navigation or another analysis submission. Ignore stale refresh responses after a newer read, route change, or unmount. |

## Technical Requirements

- Reuse the current `AuthPanel`, conversation detail, profile permissions, and endpoints documented in the [Draft API](../api/endpoints.md#edit-and-review-a-draft). Do not infer review ability from a role name; use the returned permission list and allow backend authorization to decide.
- Use credentialed no-store requests. Writes require a fresh CSRF token and JSON content type. Preserve the exact timestamp string, including fractional seconds.
- Validate UUIDs, parent identifiers, status values, `requires_human_review`, timestamps, reviewer fields, text, and pagination before rendering. Do not render partial or mismatched nested resources.
- Use server revision values for every subsequent save or decision. Do not locally synthesize `updated_at`.
- Disable editing and decisions after a terminal status. Approval and rejection are final under the existing contract.
- Keep server diagnostics, provider output, session cookies, and customer data out of routine logs and sanitized errors.
- Do not persist draft content in browser storage or add local database state.

## Data Contracts

Use the existing nested endpoints under `/api/conversations/{conversation_id}/messages/{message_id}/drafts/`. `PATCH /{draft_id}/` takes `{ "text": string, "expected_updated_at": ISO-8601 string }`. `POST /{draft_id}/review/` takes `{ "decision": "approved" | "rejected", "expected_updated_at": ISO-8601 string }`. Successful operations return the updated draft. The server returns `403` for missing grants/CSRF, `404` for mismatched scope, and `409` for stale or finalized resources. See the linked API reference for the complete response shape.

## Edge Cases and Failure Behavior

- Missing or empty draft pages show an honest no-draft state; do not synthesize a draft from analysis fields.
- A `403` is reconciled with `/api/auth/me/` to distinguish an expired session from an authenticated user without the requested grant.
- On `409`, do not overwrite the editor with a guessed merge or silently repeat the write. Reload the current draft and show its current revision/state.
- If the request times out after the server may have committed, GET the draft before enabling another decision; show the server state if it is terminal.
- On navigation/unmount, ignore late responses and do not display data under another message.
- Unsaved text is not the persisted revision. Review controls remain disabled until the editor is saved successfully or explicitly discarded.
- Malformed API payloads and unexpected fields are not treated as successful writes.

## Acceptance Criteria

- [ ] Draft reads and edits are scoped to the currently displayed conversation and message (FR-01 through FR-03).
- [ ] Edit and review controls follow current explicit permissions and preserve exact server revisions (FR-02 through FR-06).
- [ ] Stale/conflicting requests, repeated actions, terminal states, and uncertain outcomes cannot display false success or overwrite newer server state (FR-06 through FR-08).
- [ ] Draft text remains text-only; approval/rejection never creates or sends a customer message (FR-05, FR-09).
- [ ] Unauthorized, expired-session, validation, not-found, malformed-response, network, and conflict states are tested and recover safely (FR-07, FR-08).
- [ ] Existing backend CSRF, scope, permission, conflict, and concurrency contracts pass PostgreSQL regression tests; no backend API or migration change is introduced.
- [ ] Frontend lint, typecheck, formatting, tests, and production build pass.
- [ ] Frontend architecture, testing documentation, roadmap, and progress tracker reflect verified behavior.
- [x] When edit and review permissions coexist, approval/rejection is blocked until the reviewer explicitly saves or discards unsaved text (FR-10).
- [x] A page refresh discovers an existing authorized draft through read-only GET without submitting analysis (FR-11).
- [x] Successful asynchronous analysis refreshes the matching draft collection once, without a second analysis POST, and stale overlapping reads cannot replace newer draft data (FR-12).

## Test Plan

- API-client tests for cookie/CSRF behavior, payload schemas, permission/status mapping, exact timestamp round-tripping, and sanitized errors.
- Component tests for pending/terminal drafts, edit/save/discard, unsaved-edit review blocking, permission-sensitive review actions, success, validation, empty state, and accessible action labels.
- Conversation-detail test verifies persisted drafts are loaded by GET after refresh without an analysis POST.
- Integration test starts with an empty draft collection, completes a queued analysis job, and verifies the newly available draft appears after a second GET with only one analysis POST.
- Test stale revision `409`, finalized drafts, concurrent/double clicks, timeout after possible commit, 403/session confirmation, 404 parent mismatch, network/5xx, malformed payloads, and late responses after navigation.
- Verify the displayed text matches the server response after save and review, and no message-send API call occurs.
- Run frontend regressions and PostgreSQL draft API/review integration tests.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Frontend quality and tests | `frontend/` | `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run format:check`, `npm.cmd run test:run`, `npm.cmd run build` | All checks pass |
| Draft API and review workflow | `backend/` | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_draft_api.py support/tests/test_analysis_review_flow.py` | PostgreSQL tests pass |
| Django and schema checks | `backend/` | `python manage.py check`, `python manage.py makemigrations --check --dry-run` | Checks pass; no migration changes |

## Documentation

Update the [frontend architecture](../architecture/frontend.md), [testing guide](../development/testing.md), and user-facing setup guidance for the reviewed draft UI. Existing API documentation should remain unchanged unless inspection finds it inaccurate.

## Dependencies and Follow-up Tasks

TASK-018 provides the draft APIs and review permissions. TASK-021 provides conversation/message context. TASK-022 provides the analysis panel that starts jobs. TASK-024 owns broader accessibility and usability improvements.

## Implementation Notes

`updated_at` is the concurrency token; preserve the exact string returned by Django, including fractional seconds. A passing automated safety check is advisory and does not approve a draft. Approval is not delivery.
