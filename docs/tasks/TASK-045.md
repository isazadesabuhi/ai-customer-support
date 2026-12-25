# TASK-045 — Automatic analysis of incoming customer messages

| Item | Value |
| --- | --- |
| Phase | Phase 8 — Customer Communication and Ticket Management |
| Status | Completed |
| Dependencies | [TASK-043](TASK-043.md) |

## Requirements

- Allow an operator to opt a mailbox into automatic analysis using a designated active support account with the existing analysis permissions. Revalidate the designation and account permissions before the worker uses providers or saves an automatic result.
- For each newly accepted customer email, admit one job through the existing quota, deduplication, language, and draft safety pipeline. Ignore replays, loops, outgoing messages, and disabled mailboxes.
- Preserve the email when quota or admission configuration rejects automatic work. Show staff the automatic job or the admission outcome in the ticket. Provide the existing manual analysis action where eligible.
- Keep drafts pending human review and retain the independent send action.

## Verification

Use synthetic inbound requests and a fake LLM. Cover account and permission changes, worker success, replay, quota rejection, mailbox scope, and staff status display. Run local targeted integration and frontend tests and the full hosted CI suite.
