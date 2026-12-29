# TASK-062 — Track company-level AI usage and cost

| Item | Value |
| --- | --- |
| Phase | 11 — Commercial Launch |
| Status | Completed |
| Dependencies | [TASK-039 — dashboard](TASK-039.md), [TASK-040 — workspace isolation](TASK-040.md), [TASK-061 — billing](TASK-061.md) |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [billing](../architecture/billing.md), [API reference](../api/endpoints.md) |

## Objective and current behavior

Give a company manager a daily account of AI work in their workspace. They should be able to see how much output capacity has been reserved, how many tokens the provider reported, what the priced portion is estimated to cost, and where evidence is missing.

The analysis worker already records stage executions with nullable usage in `support/analysis_usage.py`. The operator snapshot aggregates reported counts. Conversation summaries use a separate provider path and share the analysis quota reservation in `support/analysis_limits.py`. Counting analysis stages alone would omit summary calls. Each company already has its own database, which holds its quota rows and billing state. TASK-061's outstanding Stripe sandbox check stays open and is independent of reading workspace usage and enforcing local budgets.

## Mandatory scope and acceptance criteria

- [x] **FR-01 — Attribute usage.** Cover tenant-triggered analysis (including automatic and chatbot submissions) and conversation summaries. Use the same metering path for a workflow regardless of its entry point. Record provider/model identity, UTC time, operation, and available counts for successful and failed calls. Reprocessing the same observation must leave totals unchanged. Count distinct observed attempts separately. If a timeout, retry, or interrupted worker leaves consumption uncertain, preserve that uncertainty.
- [x] **FR-02 — Report coverage.** Aggregate input, output, and provider-reported total tokens independently. Preserve reported zero. For each measure expose the known subtotal and how many observations supplied it. Identify incomplete or missing observations for admitted work. An empty day, a fully unreported day and a partially reported day must be distinguishable. Use existing attributable stage records where available. Document when summary metering starts and any historical gaps.
- [x] **FR-03 — Estimate cost.** Use operator-configured, effective-dated provider/model prices in USD per million input and output tokens. Multiply each known count by its matching rate using decimal arithmetic, sum before rounding for display, and return a decimal string. Show the priced subtotal and coverage. A reported total alone cannot determine the input/output split. Missing prices or counts leave the affected component unknown. A later price change must preserve earlier estimates. Reject negative, non-finite and overlapping rate entries.
- [x] **FR-04 — Enforce the workspace budget.** Use a configurable daily company output-token reservation limit with the existing deployment ceiling and per-user limits. Without an override, retain current limits. At admission reserve worst-case output including configured retries, once per accepted operation, in the same workspace transaction as job creation or summary admission. Permit exact fits. Reject an over-limit operation before any provider call using the existing quota error and retry interval. Preserve replay, polling, rollback and UTC rollover behavior. Missing usage never restores reserved capacity.
- [x] **FR-05 — Expose a manager report.** Add a read-only session-authenticated `GET /api/auth/ai-usage/` for the resolved workspace. Accept one optional ISO calendar `date` (defaults to today in UTC). Invalid or duplicate dates return 400. Apply the existing manager/superuser permission before aggregation, including in standalone mode. Billing opt-in is unnecessary. Use workspace routing for every read and write. Return sanitized service errors on database failure.

## Report contract

Return the UTC date, operation breakdown and company totals for FR-01–03, plus the day's reserved output tokens and the effective reservation limit for admission. Label a current configured limit explicitly if displaying it for a historical date. Use nullable integer token subtotals and a nullable estimated USD subtotal. A null subtotal means no corresponding evidence, while a known zero is numeric zero (a decimal string for money). Include coverage counts alongside partial sums and identify periods preceding metering. Reservations belong to the admission date and usage to the observation date, even when a job crosses midnight. Keep these measures separate at aggregation time.

The response contains aggregates only. Exclude customer content, user and request identifiers, prompts, credentials, invoice data and raw provider payloads. Keep existing billing, dashboard, monitoring and submission contracts compatible. Stripe charges, invoice reconciliation, cross-company reporting and operator CLI evaluations fall outside the task. A dashboard visualization is optional.

## Verification and documentation

1. With fake providers, exercise analysis, summary, failures, retries, duplicate observations and a missing completion. Compare reported totals to synthetic observations, including null, zero, total-only and partially priced cases. For a fixture with 1,000 input tokens at USD 2 per million and 500 output tokens at USD 8 per million, expect USD 0.006. Repeat after a future rate change.
2. With isolated PostgreSQL databases, use matching record IDs in two workspaces and different prices or budgets where supported. Verify host/session isolation, manager access, rejection of unauthorized reads, empty periods and UTC boundaries. Race two admissions for the last available capacity and force a transaction rollback. Check both job and summary paths.
3. From `backend/`, run Ruff lint and format checks, Django system checks and migration drift checks, the database-free suite and the isolated PostgreSQL suite per the [testing guide](../development/testing.md). Include quota, monitoring, summary, billing and workspace regressions. Use synthetic data and mocked provider transports.
4. Update the API reference and operator documentation with units, rate configuration, budget defaults, coverage limits and recovery semantics. Record actual verification and independent review in the [progress tracker](progress.md).
