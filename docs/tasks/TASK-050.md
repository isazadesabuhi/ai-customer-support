# TASK-050 — Multilingual chatbot replies

| Item | Value |
| --- | --- |
| Phase | Phase 9 — Embeddable chatbot |
| Status | Completed |
| Dependencies | [TASK-035](TASK-035.md), [TASK-036](TASK-036.md), [TASK-037](TASK-037.md), [TASK-038](TASK-038.md), [TASK-046](TASK-046.md), [TASK-047](TASK-047.md), [TASK-049](TASK-049.md), [TASK-066](TASK-066.md), [TASK-069](TASK-069.md), [TASK-070](TASK-070.md), [TASK-071](TASK-071.md) |

## Requirements

- Allow managers to opt a pilot widget into automatic answers. Queue at most one reply per accepted visitor message, with bounded admission, worker recovery, and a safe fallback.
- Use only chatbot-approved workspace documents for public answers. Combine bounded lexical and available semantic results. Run the existing typed language, classification and draft safety workflow in English or French. Honor the visitor's preference, followed by detected supported language and the widget default. Include public source labels and recheck source publication and passage text before storing a reply.
- A structured order-status request may read authoritative order facts for the verified customer only. Validate ownership and active verification when producing and reading a private reply. Keep business facts outside model prompts and reject unsupported facts, private data requests, and external actions.
- Store answers as separate chat channel events. Include a localized fallback when the safe answer or provider is unavailable. Leave automatic replies disabled by default.

## Verification

Use synthetic accounts and documents, fake AI workflow and embeddings, and PostgreSQL. Cover public publication scope, source withdrawal, configured language, replay and worker expiry, cross-customer lookups, and revoked verification. Run local targeted checks and full hosted CI.
