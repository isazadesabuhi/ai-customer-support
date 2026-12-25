# TASK-042 — Ticket assignment, escalation, and resolution

| Item | Value |
| --- | --- |
| Phase | Phase 8 — Customer Communication and Ticket Management |
| Status | Completed |
| Dependencies | [TASK-041](TASK-041.md) |

## Requirements

- Staff with conversation read access can view assignment, escalation and the paginated ticket activity log. Staff with the change grant can assign open or pending tickets to an active workspace support user by username, unassign them, escalate with a reason, or resolve them. A resolved ticket can be reopened. Closed tickets are terminal.
- A ticket that is escalated stays in its current status and appears in the escalated queue. Resolution clears active escalation and preserves the audit record. Reopening returns the ticket to open. Assignment is retained on resolution and reopening.
- Add inbox queues for assigned to me, unassigned, and escalated tickets. Keep channel and status filtering composable.
- Enforce session, CSRF, workspace and role checks. Apply a revision check and row lock before changes. Every accepted change and its audit event commit together. Reject stale or ineligible operations without writing either record.

## Contracts

`GET /api/conversations/{id}/workflow/` returns current assignment, status, active escalation and revision. PATCH accepts an `action` of `assign`, `unassign`, `escalate`, `resolve`, or `reopen` with `expected_updated_at`. Only `assign` takes `assignee` and only `escalate` takes a nonblank `reason`, up to 500 characters. Invalid input is `400`. A stale revision or ineligible state is `409`. GET `/workflow/events/` returns immutable paginated event summaries. The inbox accepts optional `queue=mine|unassigned|escalated`.

## Verification

- [x] Covered role and CSRF checks, active assignees, transitions, queue filters, concurrent writes, and audit history.
- [x] Verified staff controls and stale-write handling in the targeted frontend suite.
