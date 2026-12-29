# TASK-047 — Public chatbot API and visitor identity

| Item | Value |
| --- | --- |
| Phase | Phase 9 — Embeddable chatbot |
| Status | Completed |
| Dependencies | [TASK-038](TASK-038.md), [TASK-040](TASK-040.md), [TASK-041](TASK-041.md), [TASK-046](TASK-046.md) |

## Requirements

- Provide a versioned, opt-in browser API for creating, reading and revoking a visitor session and posting and reading its shared messages. An opaque public widget UUID selects an installation within the existing workspace host. Bind each session to its widget and exact approved origin. Use short-lived opaque bearer credentials separate from Django staff cookies.
- Store one chat-channel ticket on the first accepted message. Limit session creation and accepted messages, cap request bodies, support idempotent retries, and expose only channel-visible text in visitor history.
- Provide one-time, short-lived proofs issued by an operator after authenticating the customer out of band. Bind each proof to a specific visitor session and an existing active customer account link. Never accept email or customer identifiers as proof from the browser. Recheck account and link status to determine current verification.
- Require the explicit process-level pilot switch and an enabled widget. Installations default to disabled. Reserve automated replies, operational metrics, wider abuse controls and public production release for subsequent tasks.

## Verification

Exercise session and proof expiry, revocation, scope and replay, separate staff authentication, exact-origin CORS, private history exclusion, request limits, database-backed admission, and concurrent duplicate submission. Run PostgreSQL tests and hosted CI with synthetic data.
