# TASK-048 — Embeddable chatbot widget

| Item | Value |
| --- | --- |
| Phase | Phase 9 — Embeddable Chatbot |
| Status | Completed |
| Dependencies | [TASK-047](TASK-047.md) |

## Requirements

- Ship a standalone browser script and stylesheet. Install using the workspace URL and public widget UUID. Use the existing visitor API, keep the bearer credential in memory for the page lifetime, and scope styles and controls inside a shadow root.
- Give a visitor a mobile-sized launcher, keyboard-accessible message and verification forms, readable status changes, and an explicit end-session action. Keep focus predictable when opening or closing and render all message text as text.
- Load shared history, retain an idempotency key after uncertain submissions, and handle disabled widgets, expiry and connectivity failures. Repeated script tags for the same widget must mount only one launcher.
- Provide an external-site example and installation instructions. Appearance configuration and live updates belong to TASK-049 and TASK-051.

## Verification

Run component and browser contract tests for installation, session creation, typed and retried messages, unsafe input, denied or expired sessions, and keyboard and mobile behavior. Verify both static assets are served by a production frontend build.
