# TASK-052 — Chatbot security and abuse prevention

| Item | Value |
| --- | --- |
| Phase | Phase 9 — Embeddable Chatbot |
| Status | Completed |
| Dependencies | [TASK-047](TASK-047.md), [TASK-048](TASK-048.md), [TASK-049](TASK-049.md), [TASK-050](TASK-050.md), [TASK-051](TASK-051.md) |

## Requirements

- Keep the chat surface off by default. In production, require explicit release approval in addition to the pilot switch and HTTPS. Apply the gate to browser routes, staff publishing and workers. Staff endpoints retain their existing same-origin and CSRF policies.
- Keep origin matching exact. Changing widget enablement or its allowlist invalidates its outstanding visitor credentials. Scope every credential and its private history to its workspace, installation, origin and active customer verification.
- Add shared PostgreSQL request limits for each workspace, direct peer and live session. Apply a smaller budget to verification and a workspace-wide daily budget to automated answers. Use an optional exact trusted-proxy allowlist and accept only the single address provided by that proxy. Return a bounded retry delay and retain no raw requester IP in the counters.
- Enforce bounded request JSON, body size, preflight behavior and response headers. Document proxy limits, counter cleanup, and the remaining privacy and operational release checks.

## Verification

Use synthetic requests to verify application-controlled denial, authorization separation, release gates, dropped origins, size limits, queue budgets and parallel rate admission. Recheck existing source and output safety with fake AI. Run local targeted checks and full hosted CI. Production infrastructure and policy approval are separate release steps.
