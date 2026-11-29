# TASK-021 — Build the Conversation Detail Page

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 4 — Frontend |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-004, TASK-005, TASK-019, TASK-020 |
| Related documents | [API endpoints](../api/endpoints.md#retrieve-a-conversation), [frontend architecture](../architecture/frontend.md), [authentication architecture](../architecture/authentication.md) |

## Context

TASK-020 provides a session-authenticated conversations inbox. Django already exposes a permission-protected conversation detail endpoint and a paginated message-list endpoint ordered chronologically. The frontend does not yet have a conversation detail route.

## Objective

Allow a support user to open a conversation from the inbox or a direct URL and review its metadata and message history using the existing backend contracts.

## Mandatory Scope

- Add a direct route at `/conversations/{conversationId}/`.
- Link inbox conversation subjects to their detail routes.
- Display the conversation subject, status, customer summary, and timestamps.
- Display the authorized conversation's messages in chronological order, with sender, content, and timestamp.
- Support the message API's pagination and provide accessible return navigation to the inbox.
- Handle loading, empty history, malformed ID/data, not found, expired session, permission denial, service/network failure, retry, and stale-page recovery.
- Reuse the existing session authentication and sign-out behavior.

## Optional Improvements

- None. Search, message composition, AI analysis, and draft editing are separate tasks.

## Out of Scope

- New backend endpoints, API/model changes, message creation, status changes, analysis submission or display (TASK-022), draft generation/edit/review, attachments, and real-time updates.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Selecting a conversation subject from the inbox navigates to `/conversations/{id}/`; the route also loads when opened directly or refreshed. |
| FR-02 | After the existing session check confirms a support user, load `GET /api/conversations/{id}/` and show the returned subject, status, customer name/email, and created/updated timestamps. |
| FR-03 | Load messages from `GET /api/conversations/{id}/messages/?page=1&page_size=20` and render the API's chronological order with distinct text labels for customer, agent, and system messages. |
| FR-04 | Previous/Next controls follow the message response's pagination availability, show the current range and total, and do not navigate to response-provided URLs. |
| FR-05 | A user can return to the inbox using a labeled link. The detail page provides a clear page heading and message-history landmark. |
| FR-06 | Loading, successful empty history, missing conversation, expired session, authenticated permission denial, invalid response, network/server error, and stale-page cases produce distinct, sanitized UI states. Recoverable failures offer retry or return-to-first-page actions. |
| FR-07 | A `403` from either detail request is followed by `/api/auth/me/`. An anonymous result returns the existing auth panel to sign-in; an authenticated result shows permission denial. A failed session check shows a retryable access-verification error. |
| FR-08 | Detail and message GET requests send the session cookie, use no-store caching, and do not send mutation bodies or CSRF headers. |

## Technical Requirements

- Use the existing conversation and message read APIs and their current serializers and permissions. Do not change backend behavior or schema.
- Use a Server Component route shell and the existing client-side authentication owner. The route must work without requiring the user to visit the inbox first.
- Validate route IDs and API response shapes before rendering. Malformed data must not result in partial or unsafe rendering.
- Render message content as text; do not use raw HTML rendering.
- Preserve backend chronological message order and page-number pagination. Treat `next` and `previous` as availability indicators only.
- Ignore or cancel stale requests when the conversation or page changes. Keep error text free of raw server payloads and customer data.
- Use existing frontend dependencies and conventions.

## Data Contracts

The conversation response follows the existing detail schema: UUID `id`, `subject`, status (`open`, `pending`, `resolved`, `closed`), customer (`id`, `name`, `email`), and ISO-8601 `created_at`/`updated_at`.

The message endpoint returns `{count, next, previous, results}`. Each message contains UUID `id`, sender (`customer`, `agent`, `system`), `content`, and ISO-8601 `created_at`. Messages are ordered by `created_at`, then `id`, ascending. The UI requests page size 20; the API allows 1–100.

## Edge Cases and Failure Behavior

- Invalid route IDs are rejected locally without sending a request.
- A `404` displays a not-found state with a link back to the inbox.
- A `403` is not assumed to mean session expiry; confirm with the current-user endpoint.
- If conversation details load but message access is denied, do not display message data and provide the permission-denied state.
- Network, `5xx`, and malformed-response failures expose safe messages and retry actions.
- An empty message result on page one is a valid empty history. An empty later page or the API's page-out-of-range response is recoverable by returning to page one.
- Responses from a prior route or page must not replace the current view or force a stale session transition.
- A message list must not expose messages from another conversation; the API's nested route and permissions remain authoritative.

## Acceptance Criteria

- [x] Inbox subject links open the matching conversation route, including direct navigation and refresh.
- [x] The detail page renders only the existing summary fields and messages returned for that conversation.
- [x] Message sender labels, content, timestamps, chronological order, empty history, and pagination are correct.
- [x] User can return to the inbox, and existing sign-in/sign-out behavior works on the detail route.
- [x] Expired session, permission denial, not found, network/5xx, invalid data, and stale-page recovery are distinct and tested.
- [x] Stale requests cannot replace the current conversation or page.
- [x] Page structure and controls use accessible headings, links, status/error announcements, and keyboard-operable native controls; layout uses responsive styles.
- [x] No writes, new API endpoints, model changes, or migrations are introduced.
- [x] Frontend lint, typecheck, formatting, tests, and production build pass.
- [x] Relevant backend detail/message/permission contract tests pass and migration synchronization is unchanged.
- [x] Architecture, setup/testing documentation, roadmap, and progress tracker match the verified implementation.

## Test Plan

- Test route parameter validation, summary/message schema validation, status/sender values, timestamps, and pagination metadata.
- Component-test loading, summary rendering, sender labels, text safety, empty history, pagination, and return navigation.
- Test `403` session confirmation (expired versus authorized profile), `404`, network/`5xx`, malformed JSON/payload, retry, stale page, and stale route/page responses.
- Verify credentialed read-only requests, no mutation calls, and no unauthorized message rendering.
- Run existing backend conversation detail, message list, and permission tests with isolated PostgreSQL.

## Verification

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Frontend lint | `frontend/` | `npm.cmd run lint` | Pass with zero warnings |
| Frontend typecheck | `frontend/` | `npm.cmd run typecheck` | Pass |
| Frontend tests | `frontend/` | `npm.cmd run test:run` | All tests pass |
| Frontend formatting | `frontend/` | `npm.cmd run format:check` | Pass |
| Frontend build | `frontend/` | `npm.cmd run build` | Production build succeeds |
| Conversation/message/permission API regressions | `backend/` | `python -m pytest -m postgres --ds=config.postgres_test_settings support/tests/test_api_conversations.py support/tests/test_api_messages.py support/tests/test_api_permissions.py` | PostgreSQL tests pass |
| Migration synchronization | `backend/` | `python manage.py makemigrations --check --dry-run` | No model changes detected |

See the [TASK-021 verification record](progress.md#task-021-verification) for actual results and limitations. PostgreSQL connectivity and the isolated API suite passed. Docker CLI management was unavailable because the engine pipe denied access; browser-level viewport testing was not run.

## Documentation

Update frontend and overview architecture, local setup/testing guidance, project README references, roadmap, and progress tracker. Do not change the API reference unless inspection finds it inaccurate.

## Dependencies and Follow-up Tasks

TASK-020 supplies the inbox and TASK-019 supplies the session flow. TASK-022 owns analysis presentation; TASK-023 owns draft editing. Neither is implemented here.

## Implementation Notes

The frontend detail route must reuse the existing auth panel so an expired session can return to sign-in and a successful sign-in can continue to the direct route. The current message endpoint is chronological ascending and paginated, so navigation proceeds through older-to-newer pages.
