# TASK-051 — Live messaging and human takeover

| Item | Value |
| --- | --- |
| Phase | Phase 9 — Embeddable Chatbot |
| Status | Completed |
| Dependencies | [TASK-042](TASK-042.md), [TASK-047](TASK-047.md), [TASK-048](TASK-048.md), [TASK-049](TASK-049.md), [TASK-050](TASK-050.md) |

## Requirements

- Keep the visitor transcript and staff chat view current using bounded polling that pauses when the page is hidden. Retain the visitor cursor and idempotency key across temporary connection failures.
- Let visitors request a human after a chat starts when the installation allows handoff and is within support hours. Show waiting and human-owned states in the widget and staff inbox. Let authorized staff take over an unassigned chat or one assigned to them.
- Publish staff replies through an explicit, CSRF-protected channel action by the current assignee. Repeated requests with the same identifier must resolve to the same reply. Staff notes and draft approval remain internal.
- Stop queued and in-flight automatic replies when a handoff is requested or staff takes over, and serialize final output with mode changes. Resolved or closed tickets stop accepting new replies.

## Verification

Exercise visitor and staff access boundaries, office-hours behavior, simultaneous takeover, chatbot suppression including in-flight inference, duplicate sends, terminal tickets and frontend refresh. Run targeted PostgreSQL and frontend tests, and hosted CI.
