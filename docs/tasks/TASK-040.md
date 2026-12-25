# TASK-040 — Multi-company SaaS capabilities

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Priority | Next in roadmap order |
| Status | Partially Completed |
| Dependencies | PostgreSQL, staff sessions, analysis jobs and quotas, knowledge retrieval, verified lookups, and dashboard |
| Related documents | [Authentication](../architecture/authentication.md), [support data model](../architecture/data-model.md), [deployment guide](../deployment/README.md), and [commercial delivery plan](commercial-delivery-plan.md) |

## Objective

Serve multiple company workspaces with the existing APIs and frontend while isolating company records and credentials. Use one PostgreSQL database per company and an opt-in shared HTTP application that selects the database from an operator-configured hostname. Company accounts and sessions live in that company's database.

## Scope and requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Configure each company with an exact DNS hostname, a distinct PostgreSQL database and dedicated credentials. Reject invalid or duplicate mappings at startup. The shared HTTP application has no working default database, and unknown hosts fail before authentication or application queries. |
| FR-02 | Resolve the authorized database for each API request through the configured host before session processing. Django role and permission checks still apply inside the selected database, including for superusers. Use a same-origin frontend per company with host-only cookies and no cross-origin credential grants in shared mode. A session from one company must never authorize data in another. |
| FR-03 | Route conversation, message, draft, analysis, document, passage, customer/order, dashboard, quota, session and account operations to the selected database. Explicitly bind transactions, row locks, commit callbacks, and database health checks to that same connection. Never use an identifier supplied in a path, body, query or custom header to select a database. |
| FR-04 | Run workers and administrative operations with standalone company-specific settings pointed at the same database. Keep retrieval approvals and provider credentials in the corresponding worker environment. The shared HTTP process must reject worker startup and must not run a provider request. One company cannot claim another company's jobs, spend its quotas, or search its vectors. |
| FR-05 | Preserve the existing standalone configuration, URL contracts and data. A legacy installation can become one configured company without moving or copying its records. Provision each new company in an empty database with its own roles and credentials. Deployment uses a trusted proxy that preserves and validates the incoming host. |

## Technical and operational boundaries

- Database names, hosts, credentials and provider keys are server-side configuration. The workspace configuration contains company aliases and explicit hostnames. Scope is request-local and is reset on normal responses and failures. Missing scope in shared mode fails closed. Business data and secrets must stay out of public errors and operational logs.
- Database isolation depends on provisioning distinct databases and least-privilege roles without cross-database grants. Each company uses the existing schema, including uniqueness constraints and user IDs, so companies can independently have the same names, emails and external order references. The shared application uses configured credentials for each database.
- In shared mode, route a single frontend build with `NEXT_PUBLIC_API_BASE_URL=/api` and the API under the same company origin. The project keeps the existing staff and customer-lookup authentication boundaries. Standalone provider programs and release commands use the existing environment with the company database and worker credentials set explicitly.
- Automated company registration, account federation, invitations, public chatbot identities, pricing/billing, and real deployment are later tasks. The isolation architecture is verified against synthetic deployments before use with real company data.

## Acceptance criteria

- [x] Two configured hosts use distinct database connections and valid independent sessions. Forged hosts, forwarded-host headers, replayed sessions and cross-company record IDs cannot expose or write another company's records (FR-01–FR-03).
- [x] The access boundary covers nested support resources, knowledge, jobs, dashboard metrics, customer/order lookups, quotas and transaction callbacks. Independent workers retrieve and process only their company's data (FR-03–FR-04).
- [x] Standalone application behavior and migrations are compatible. Operator documentation describes how to configure and verify a new company, how to reuse an existing database as one company, and how to bind workers and API routing (FR-05).
- [ ] Local verification and review evidence are recorded, and hosted CI passes before merge.

## Verification

Use two isolated PostgreSQL databases, Django session clients and fake LLM clients. Test overlapping identities, host and session boundaries, malformed configuration, scoped locks and writes, replay and queue claims, knowledge lookup, analytics and database readiness. Run the existing database-free and PostgreSQL suites, Ruff, Django checks, migration drift and documentation link checks. Existing frontend APIs and authentication tests remain relevant, including a same-origin configuration check. Hosted CI and synthetic isolation checks do not certify a production deployment.

Local implementation and review checks passed. Hosted CI remains pending. See the [verification record](progress.md#task-040--multi-company-saas-capabilities) and [operator setup](../architecture/workspaces.md).
