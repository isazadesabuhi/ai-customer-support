# TASK-044 — Outgoing email and delivery tracking

| Item | Value |
| --- | --- |
| Phase | Phase 8 — Customer Communication and Ticket Management |
| Status | Completed |
| Dependencies | [TASK-041](TASK-041.md), [TASK-043](TASK-043.md) |

## Requirements

- Let authorized staff explicitly send an approved draft from its email conversation. Approval alone never queues or sends mail. Use the existing message, permission and CSRF boundaries. Derive addresses from the recorded inbound sender and configured mailbox. Let staff view delivery state.
- Queue the reply and delivery record atomically, once per approved draft. Retain the immutable sent text, provider identity and durable attempt count. Send plain text with reply headers through the workspace worker using a worker-only Postmark token.
- Distinguish queued, sending, accepted, delivered, bounced, failed and uncertain states. Retry a bounded number of confirmed rate-limit rejections. An ambiguous timeout or interrupted send remains uncertain pending provider reconciliation. Accept authenticated delivery and bounce events scoped to the mailbox, recipient and message identity. Duplicate and out-of-order events must be safe.

## Verification

Use synthetic requests and mocked provider transport to cover authorization, CSRF, approved-draft binding, duplicate send, worker outcomes, retry and ambiguous recovery, and event correlation. Run local targeted checks and full hosted CI. Live mail and production deployment are separate from implementation verification.
