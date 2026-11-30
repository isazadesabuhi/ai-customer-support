# TASK-030 — Prepare Production Configuration

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 6 — Production and Portfolio |
| Priority | Critical |
| Status | Completed |
| Dependencies | TASK-001 through TASK-029; production configuration review |
| Related documents | [Backend architecture](../architecture/backend.md), [authentication](../architecture/authentication.md), [observability](../architecture/observability.md), [setup](../development/setup.md), [progress](progress.md) |

## Context

The project currently has a secure-by-default local Django configuration, PostgreSQL persistence, session authentication, asynchronous AI workers, and an independent Next.js application. Runtime settings do not yet enforce an explicit production host/origin allowlist, HTTPS policy, HSTS, or production database connection options. Production hosting and deployment are outside this task.

## Objective

Provide a validated Django production configuration and deployment guidance that fails closed for missing security-critical values while preserving local development and test behavior.

## Mandatory Scope

- Add explicit `production` environment validation for Django settings.
- Require a non-empty secret, explicit allowed hosts, and explicit HTTPS frontend origins in production.
- Reject production debug mode and wildcard hosts/origins.
- Enable HTTPS redirect, secure session/CSRF cookies, security headers, and configurable trusted-proxy HTTPS detection.
- Validate database connection lifetime and enforce TLS for production PostgreSQL connections.
- Define static asset collection settings and document frontend/runtime and worker process commands.
- Document all production environment variables and startup/migration/health-check steps without adding real credentials.
- Preserve the existing LLM client, PostgreSQL-backed AI quotas, session APIs, and worker contracts.

## Optional Improvements

- Provider-specific deployment manifests may be added later if a hosting target is selected.
- External secret managers and monitoring integrations remain deployment choices.

## Out of Scope

- Selecting or provisioning a host, database, domain, or paid service (TASK-032).
- CI workflow configuration (TASK-031).
- Public demo or portfolio content (TASK-033 and TASK-034).
- Changes to support models, API contracts, AI workflows, or frontend behavior.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Production settings must fail at startup when `DJANGO_SECRET_KEY` is missing, shorter than 50 characters, or has fewer than five distinct characters, or when `DJANGO_ALLOWED_HOSTS` or `DJANGO_FRONTEND_ORIGINS` are missing, blank, wildcarded, or invalid. |
| FR-02 | Production startup must reject `DJANGO_DEBUG=true`; DEBUG must remain false outside explicit local development. |
| FR-03 | Production must require HTTPS for requests, secure session and CSRF cookies, HSTS, MIME-sniffing protection, and clickjacking protection. |
| FR-04 | Forwarded HTTPS headers may be trusted only through an explicit setting and documented trusted-proxy requirement. |
| FR-05 | PostgreSQL connection age, connection timeout, and TLS mode must be validated and applied without changing the database schema. Production TLS defaults to `verify-full` and requires a valid certificate configuration from the platform. |
| FR-06 | Static files must have a defined collection destination; Django must not become an undocumented static-file production server. |
| FR-07 | Production startup must validate the existing LLM provider, API key, model, timeout, retry, and output-budget configuration without making an external request. |
| FR-08 | Configuration and deployment guidance must describe Django, Next.js, PostgreSQL, the worker, migrations, LLM credentials, quotas, logging, and readiness checks without claiming a deployment exists. |
| FR-09 | Development and test settings must retain their current contracts and must not require production-only variables. |

## Technical Requirements

- Keep settings environment-driven and validate values with `ImproperlyConfigured` messages that never include secret values.
- Reuse `frontend_origins` validation for exact CORS/CSRF origins.
- Use Django `SecurityMiddleware` settings; do not add a proxy or deployment framework dependency.
- Production database TLS must use `verify-full`, validating the server certificate and hostname. Platforms without compatible TLS need a separately reviewed deployment-specific change; this task does not weaken the default.
- Validate production LLM settings through the existing configuration schema; do not instantiate the SDK client or make provider calls during startup or health checks.
- Worker lifecycle remains the existing `run_analysis_worker` command and PostgreSQL job lease.
- No migrations or API changes are expected.

## Data Contracts

Production environment variables are documented in `backend/.env.production.example` and [setup documentation](../development/setup.md#production-configuration). No secrets are committed. `DJANGO_FRONTEND_ORIGINS` contains comma-separated exact HTTPS origins shared by CORS and CSRF validation. `DJANGO_ALLOWED_HOSTS` contains comma-separated hostnames without schemes or paths.

## Edge Cases and Failure Behavior

- Missing, whitespace-only, malformed, wildcard, or insecure production values fail during settings import with sanitized configuration errors.
- Invalid numeric database settings fail before database access.
- Database unavailability is reported through the existing sanitized readiness response and `check_database` command.
- Health checks do not contact the LLM provider or claim worker health.
- A reverse proxy must overwrite the forwarded-protocol header before Django may trust it; otherwise the setting remains disabled.
- Production launch and platform-specific persistence behavior are not verified by this configuration task.

## Acceptance Criteria

- [x] Production settings fail closed for required secrets, hosts, origins, LLM configuration, and unsafe debug configuration.
- [x] HTTPS, cookies, HSTS, and security headers are configured and covered by tests.
- [x] PostgreSQL TLS and persistent-connection settings are validated and tested.
- [x] Existing development and test settings remain compatible.
- [x] No model or migration changes are introduced.
- [x] Setup, backend architecture, deployment guidance, and environment examples describe actual settings and worker startup.
- [x] Django, migration, database-free, PostgreSQL, frontend, Ruff, dependency, and diff checks are reported with actual results; unavailable deployment evidence is recorded as a limitation.

## Test Plan

- Unit-test valid and invalid production environment combinations, including missing/blank values, wildcards, invalid origins, debug, proxy handling, HSTS, DB TLS, and connection age.
- Run existing security, session, database settings, worker, quota, health, and observability tests.
- Run the complete database-free and isolated PostgreSQL suites.
- Run Django system/database/migration checks, Ruff, pip dependency validation, and frontend lint/typecheck/tests/build using the installed runtime.
- Review the final configuration for secret leakage, unsafe defaults, proxy trust, worker compatibility, and compatibility with local/test settings.

## Verification

Run from `backend/` using the existing virtual environment and the established local PostgreSQL configuration. Run frontend commands from `frontend/`. Record the runtime versions and any unavailable Docker or dependency-audit infrastructure in `docs/tasks/progress.md`.

## Documentation

- Update [backend architecture](../architecture/backend.md), [setup](../development/setup.md), [troubleshooting](../development/troubleshooting.md), and [deployment guide](../deployment/README.md).
- Add a production-only environment example and an architecture decision record if a new durable configuration policy is introduced.
- Update the roadmap and progress tracker from verification evidence.

## Dependencies and Follow-up Tasks

TASK-031 adds reproducible CI and security scanning. TASK-032 selects/provisions and verifies a real deployment. TASK-024 accessibility validation and TASK-025 independent label adjudication do not affect configuration correctness, but must remain open; TASK-002 Docker health/persistence verification and TASK-001 runtime/dependency verification are deployment prerequisites where the selected platform depends on them.

## Implementation Notes

The current login-attempt throttle uses a process-local cache. Until a shared atomic limiter is implemented, operate one Django API process or apply a separately verified shared limiter at a trusted edge; do not claim the application throttle is global across processes. PostgreSQL-backed AI admission quotas are shared across workers. No real host, TLS proxy, production database certificate, browser cookie flow, deployment restart, or hosted worker was verified. TASK-001's Node.js 24 runtime check and development-only npm advisory remediation remain open; TASK-002 Docker stop/start persistence remains unverified. TASK-024 and TASK-025 remain partially complete for unrelated accessibility and independent-label-review requirements.
