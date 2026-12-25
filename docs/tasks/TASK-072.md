# TASK-072 — Customer satisfaction feedback

| Item | Value |
| --- | --- |
| Phase | Phase 9 — Embeddable Chatbot |
| Status | Completed |
| Dependencies | [TASK-039](TASK-039.md), [TASK-044](TASK-044.md), [TASK-051](TASK-051.md), [TASK-052](TASK-052.md), [TASK-053](TASK-053.md) |

## Requirements

- After a recorded ticket resolution, offer an optional 1–5 satisfaction rating and optional comment. Offer it in the active chat widget or through a shareable feedback link created by authorized staff for an email ticket. Email delivery continues through the existing approved reply workflow.
- Issue short-lived credentials scoped to the workspace, conversation, channel, and current resolution. Revoking or changing chat access, reopening a ticket, and credential expiry must prevent stale submissions. Accept one rating per conversation and handle concurrent and repeated submissions safely. Keep proof values out of persisted plaintext, URL paths and server logs.
- Report invitation response rate and customer satisfaction for chat and email separately. Customer satisfaction is the share of submitted ratings that are 4 or 5. Show sample counts and preserve missing data. Keep comments private and out of analytics and AI input.

## Verification

Cover chat and email collection, consent and response state, scope, expired and replaced credentials, reopen and re-resolve, concurrency, unauthorized issuance, rate denominators and frontend submission. Run local targeted checks and full hosted CI using synthetic data.
