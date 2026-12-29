# TASK-046 — Workspace automation and approval rules

| Item | Value |
| --- | --- |
| Phase | Phase 8 — Customer Communication and Ticket Management |
| Status | Completed |
| Dependencies | [TASK-042](TASK-042.md), [TASK-044](TASK-044.md), [TASK-045](TASK-045.md) |

## Requirements

- Add a workspace settings page and revision-checked API for support managers. Let managers enable automatic email analysis and drafting, route one selected category to a designated support assignee, escalate high-urgency tickets, and require a sender other than the draft reviewer. Keep policy changes and automatic decisions auditable in the workspace database.
- Keep each mailbox opt-in and its designated analysis account. Apply classification, sentiment, and urgency without calling draft generation when automatic drafting is disabled. Save only reviewed-for-safety drafts, pending human approval.
- On a successful automatic analysis, evaluate the current workspace rules. Preserve resolved and closed tickets, existing assignments and existing escalations. If both rules match an open or pending ticket, assign only when unassigned, then escalate only when no escalation exists. Ignore a routing account that has lost support access.
- Require approval and an explicit authorized send regardless of policy. Check the separate-sender control when queueing and again before dispatch. Ordinary manual analysis stays available.
- Default to the existing mailbox opt-in, standard drafts, and human approval. Automatic routing, escalation and separation of reviewer and sender are additional opt-ins.

## Verification

Use fake LLM stages and mocked email transports. Verify access, CSRF, revision conflicts, policy and decision audit, tenant isolation, routing precedence, classification without drafting, and strict approval enforcement. Run targeted local tests and full hosted CI.
