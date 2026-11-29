# TASK-019 — Implement Frontend Authentication

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 4 — Frontend |
| Priority | High |
| Status | Completed |
| Dependencies | TASK-005, TASK-014, TASK-016, and TASK-018 |
| Related documents | [Authentication architecture](../architecture/authentication.md), [frontend architecture](../architecture/frontend.md), [authentication endpoints](../api/endpoints.md) |

## Context

The Next.js app currently displays a static foundation page. Django provides session-based login, CSRF bootstrap, current-user, and logout endpoints. Protected support APIs use explicit permissions.

## Objective

Let a support agent sign in through Django, view their authenticated identity, and sign out from the browser using Django sessions.

## Scope

- Replace the static landing page with a compact, accessible sign-in and authenticated-session view.
- Add a browser API client for CSRF bootstrap, login, current-user lookup, and logout.
- Show authentication, loading, and sanitized error states.

## Out of Scope

- Conversation inbox, conversation detail, analysis display, draft editing, and review UI (TASK-020 through TASK-024).
- Registration, password reset, credential storage, JWT, and OAuth.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | A visitor can submit a username and password. The client bootstraps CSRF and posts credentials to Django. |
| FR-02 | On successful login, the client obtains the current user from Django and displays their username and role. |
| FR-03 | An authenticated user can log out with CSRF protection, after which the signed-out view is shown. |
| FR-04 | Invalid credentials, expired sessions, unavailable backend, and invalid responses produce recoverable, non-sensitive status messages. |
| FR-05 | The client sends session cookies with requests and keeps passwords, session IDs, and CSRF tokens out of persistent browser storage. |

## Technical Requirements

Use Django's session cookie as the credential and the documented `X-CSRFToken` flow for unsafe requests. Send `credentials: 'include'` for cross-origin API requests. Keep the API base URL configurable through a browser-visible URL setting with a local default that matches the Django development server. Never place credentials in `NEXT_PUBLIC_` configuration. Use server rendering for the page shell and a client component for form state and browser requests.

## Data Contracts

Follow the exact request and response contracts in the [API reference](../api/endpoints.md#log-in). Login accepts only username and password. The current-user response provides the numeric user ID, username, support role, and permission codes. Logout is a CSRF-protected POST with no body and returns 204.

## Edge Cases and Failure Behavior

Handle failed CSRF bootstrap, rejected credentials, expired or unassigned sessions, malformed JSON, non-success HTTP responses, network failure, and an expired session during logout. Do not display raw backend details or credentials. A login succeeding while current-user lookup fails must leave the interface in a recoverable state and allow the user to retry or sign out.

## Acceptance Criteria

- [x] FR-01 through FR-05 are demonstrated by frontend tests using mocked fetch responses.
- [x] Cookie credentials and CSRF headers match the backend contract.
- [x] Loading, rejected-login, backend-unavailable, authenticated, and logout states are accessible and understandable.
- [x] Passwords and session or CSRF values are not written to localStorage or sessionStorage.
- [x] Frontend lint, typecheck, tests, and production build pass.
- [x] Setup, API, and architecture documentation describe the implemented flow.

## Test Plan

Use mocked `fetch` to verify CSRF bootstrap before login/logout, `credentials: 'include'`, request bodies and headers, current-user loading, rejected credentials, expired sessions, network failures, and successful logout. Verify form labels, status announcements, and disabled/loading behavior with React Testing Library. No real credentials or backend account are needed for the automated tests.

## Verification

From `frontend/`, run `npm.cmd run lint`, `npm.cmd run typecheck`, `npm.cmd run test:run`, and `npm.cmd run build`.

## Documentation

Update the frontend and authentication architecture, frontend setup guide, API reference, and testing guide. Record actual checks in the [progress tracker](progress.md).

## Dependencies and Follow-up Tasks

The backend authentication contract is implemented in TASK-005. TASK-020 through TASK-024 will build the support workspace on this authenticated session.

## Implementation Notes

The session cookie remains HttpOnly. JavaScript holds the masked CSRF token only in memory and obtains a fresh token after login rotates the CSRF cookie.
