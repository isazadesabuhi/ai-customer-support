# TASK-060 — Company registration and onboarding

| Item | Value |
| --- | --- |
| Phase | Phase 11 — Commercial Launch |
| Status | Completed |
| Dependencies | [TASK-040](TASK-040.md), [TASK-046](TASK-046.md), [TASK-049](TASK-049.md), all completed |
| Architecture | [Workspace provisioning and routing](../architecture/workspaces.md), [staff authentication](../architecture/authentication.md) |

## Objective

Let a verified company representative activate a provisioned workspace and invite support agents or managers. Use the existing host-to-database routing, Django groups, sign-in flow and isolated simulation at `/demo`.

## Requirements and contracts

1. A trusted operator verifies the company and initial representative independently, provisions an empty workspace per TASK-040, then records the company name and representative email with a standalone management command. Activation requires a single-use invitation sent to that mailbox. A repeat command may replace a pending invitation for the same company and recipient. It cannot take over an active or existing staff installation.
2. An activated workspace exposes its organization name and member invitation form to current managers and superusers. Managers can issue or replace an invitation to one email for exactly one existing support role. Recheck the issuer's authority at redemption. Member onboarding cannot promote an existing account.
3. Anonymous redemption accepts a code, username and password on the workspace host with CSRF protection. Create the user and group membership, consume the invitation and activate the organization atomically. Enforce expiry, reject reuse and concurrent double redemption, and preserve the existing sign-in flow. The requesting browser cannot select a database or assign a role at redemption.
4. Persist only a digest of a random invitation code. Deliver codes by private email, never in API responses, logs, query strings or browser storage. A failed delivery is recoverable by reissuing. Unknown, expired and wrong-workspace codes produce the same public error.
5. Provide an accessible onboarding page with links to sign-in and the existing synthetic demo. Keep current workspace accounts, permissions, automation settings and chatbot configuration compatible. Billing, public database provisioning, domain registration and real mail delivery tests are outside this task.

## Acceptance and verification

- Exercise verified bootstrap, manager and agent enrollment, manager-only invitation issuance, stale issuer, expiry, replacement, duplicate account, concurrent redemption and delivery failure using synthetic data and fake mail.
- Verify CSRF enforcement and replay attempts between two isolated PostgreSQL databases, plus the existing staff and workspace isolation regressions.
- Verify the browser forms with mocked APIs. Run frontend tests, formatting, lint, type checking and production build. Run backend checks, Ruff and migration drift checks. Record actual results and independent review in the progress tracker.

Verification and independent review are recorded in the [TASK-060 progress entry](progress.md#task-060--company-registration-and-onboarding).
