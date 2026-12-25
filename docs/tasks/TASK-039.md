# TASK-039 — AI quality and support performance dashboard

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Priority | Next in roadmap order |
| Status | Partially Completed |
| Dependencies | Conversations, analysis jobs, draft review, and staff authentication on main |
| Related documents | [Support data model](../architecture/data-model.md), [observability](../architecture/observability.md), and [commercial delivery plan](commercial-delivery-plan.md) |

## Objective and scope

Give Support Managers and active superusers a read-only workspace view of ticket volume, recorded AI workflow outcomes, and draft review activity. Use persisted records and show when a metric has no samples. The dashboard can be built and verified independently of the TASK-038 customer lookup PR and provisional evaluation labels.

## Functional requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Provide a private, uncached aggregate GET at `/api/support-dashboard/`. Require a current Support Manager or superuser plus the existing conversation, analysis, and draft read permissions. Evaluate authorization before querying metrics. |
| FR-02 | Show current conversation counts by open, pending, resolved, and closed status across the workspace, plus count of conversations created in the trailing 30 days. Current counts are a snapshot. |
| FR-03 | For the trailing 30 days, show analysis jobs finished successfully or with failure, the subset of failures for withheld drafts, and average processing time with its sample count. Use terminal job completion timestamps. Measure elapsed seconds from start to finish for comparable records, excluding worker timeouts and negative or missing durations. Retries with distinct finished jobs are separate observations. |
| FR-04 | Show approved and rejected drafts by review timestamp, plus average time from draft creation to review and its sample count. Exclude missing or negative durations from the mean. Approvals and rejections are human decisions, and withheld drafts are workflow outcomes. |
| FR-05 | Add a dashboard route linked from the authenticated workspace for eligible users. Show the UTC period, distinct loading, denied, unavailable/retry, and zero-data states, and a visible no-samples label for missing averages. Direct navigation still uses the authentication gate. |

## Data contracts and boundaries

- Generate the period server-side as the half-open UTC interval from 30 days before the request to its timestamp. Report both boundaries. Return counts as nonnegative integers and average durations in seconds as numbers or `null` when the sample count is zero. Each metric uses its own recorded event timestamp.
- Use a bounded set of database aggregate queries over existing tables. Keep record identifiers, customer data, message content, prompt and provider payloads, and reviewer identities outside the response. A database outage yields a sanitized unavailable response. The existing operator command is a separate interface and retains its contract.
- This task uses the single-workspace access model. Customer response times, channel delivery, CSAT, evaluated model accuracy, per-tenant reporting, pricing, and automated writes remain outside scope. Conversation status does not establish when a ticket was resolved. A draft decision does not establish customer satisfaction or message delivery.

## Acceptance criteria

- [x] An authorized user can open the dashboard and see correct aggregate counts and sample-aware durations from recorded events (FR-01–FR-05).
- [x] Unauthorized sessions cannot read or trigger aggregation. The API returns no row-level data, leaves existing interfaces compatible, and handles database outages without leaking details (FR-01, FR-05).
- [x] Time boundaries, missing and invalid durations, empty data, review outcomes, and withheld drafts are tested on PostgreSQL. Frontend tests cover data validation, rendering, retry, and access handling (FR-02–FR-05).
- [x] Applicable local regression, quality, and review checks pass and the metric definitions are documented.

## Verification

Run the database-free and isolated PostgreSQL backend suites, Ruff, Django checks, migration drift, frontend lint, formatting, type checks, tests, and production build. Use Django sessions and synthetic records for API tests and mocked API responses in component tests. Review the actual diff against the access and metric boundaries. Run hosted CI before any merge.

Local implementation and review checks passed. Hosted CI remains pending. See the [verification record](progress.md#task-039--ai-quality-and-support-performance-dashboard).

## Documentation and follow-up

Document the endpoint, dashboard navigation, formulas, and unknown-data behavior. TASK-040 adds tenant isolation. TASK-053 adds chatbot analytics, and TASK-072 adds recorded satisfaction feedback.
