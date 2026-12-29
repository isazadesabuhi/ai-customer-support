# TASK-043 — Incoming email integration

| Item | Value |
| --- | --- |
| Phase | Phase 8 — Customer Communication and Ticket Management |
| Status | Completed |
| Dependencies | [TASK-041](TASK-041.md), [TASK-042](TASK-042.md) |

## Requirements

- Accept the Postmark inbound JSON contract at a dedicated webhook. Require HTTPS at deployment, HTTP Basic authentication using a per-recipient credential, and an exact match to the provider's original recipient in the selected workspace. A mailbox must be configured before it accepts any events.
- Store normalized plain-text replies as customer messages in the unified inbox. Use the provider event UUID to deduplicate. Use RFC message references only to continue a known conversation for the same workspace mailbox and customer.
- Ignore automatic replies and mail sourced from a configured receiving address. Bound the total request to 1 MiB and stored text to the normal message limit. Retain the plain-text reply, mark truncation, and omit HTML and attachments.
- Preserve the provider event and valid internet message identifier internally. Email-derived contacts and headers do not create verified identity links or authorize private order access.
- Provide workspace-scoped management commands to configure, rotate, or disable webhook authentication. Keep the secret out of Git, logs and browser responses. Use the normal inbox and ticket views for staff.

## Contracts and verification

`POST /api/email/postmark/inbound/` returns `200` for accepted, replayed or ignored events, `401` for missing or invalid credentials, `403` for an authenticated recipient mismatch, `409` for conflicting event reuse, `413` for oversized payloads and `400` for invalid event data. The webhook credential replaces staff session CSRF only on this provider endpoint. Test compatible synthetic Postmark payloads, recipient scope, race-safe deduplication, bounded text, threading, spoofed requests, loops, malformed data and tenant isolation. Run local targeted checks and full hosted CI. Live provider and customer-data verification is outside this task.
