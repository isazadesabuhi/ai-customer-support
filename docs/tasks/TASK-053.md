# TASK-053 — Chatbot analytics

| Item | Value |
| --- | --- |
| Phase | Phase 9 — Embeddable Chatbot |
| Status | Completed |
| Dependencies | [TASK-039](TASK-039.md), [TASK-050](TASK-050.md), [TASK-051](TASK-051.md), [TASK-052](TASK-052.md) |

## Requirements

- Add a manager-only analytics view for a rolling UTC reporting window. Report recorded visitor sessions, chats, messages, handoffs, human takeover, contained resolved chats, first substantive reply time, and automatic reply job outcomes.
- Use workspace-scoped persisted events and bounded reporting windows. Expose aggregate results without transcripts, addresses, or credential identifiers.
- Define denominators and missing-data behavior. An unanswered chat does not contribute a response time. Fallback rate reflects observable outcomes and does not measure customer satisfaction or answer accuracy.

## Verification

Verify timestamps, range boundaries, denominator arithmetic, unresolved and reopened tickets, excluded fallback replies, empty results, authorization, workspace isolation, and frontend display. Run local targeted checks and full hosted CI.
