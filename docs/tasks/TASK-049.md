# TASK-049 — Chatbot appearance and behavior settings

| Item | Value |
| --- | --- |
| Phase | Phase 9 — Embeddable Chatbot |
| Status | Completed |
| Dependencies | [TASK-047](TASK-047.md), [TASK-048](TASK-048.md), [TASK-066](TASK-066.md) |

## Requirements

- Let authorized workspace managers create and configure widgets from the support workspace. Settings include enablement, exact approved origins, plain-text title and welcome message, accent color, default and available reply languages, office hours, and whether visitors can request human handoff.
- Validate all settings on the server and prevent stale manager edits. Return only customer-facing settings through the origin-bound public endpoint. Keep the existing pilot switch independent from installation enablement.
- Apply branding, language preference, and office-hours display in the installed widget. Save the selected language to the visitor session. Fall back to the installation default if the previous selection is disabled.

## Verification

Cover manager authorization and CSRF, revision conflicts, input validation, tenant and origin isolation, DST-aware office hours, supported-language changes, and literal rendering of customer-facing labels. Run local targeted checks and full hosted CI. TASK-051 applies the handoff setting to live messaging.
