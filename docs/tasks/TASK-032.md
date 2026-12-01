# TASK-032 — Deploy the Application

## Overview

| Item              | Value                                                                                                                                               |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| Phase             | Phase 6 — Production and Portfolio                                                                                                                  |
| Priority          | Critical                                                                                                                                            |
| Status            | Partially Completed                                                                                                                                 |
| Dependencies      | TASK-030 production configuration; TASK-031 CI; authorized hosting environment, domain, managed PostgreSQL, and deployment credentials              |
| Related documents | [Deployment guide](../deployment/README.md), [production configuration](TASK-030.md), [CI](TASK-031.md), [testing guide](../development/testing.md) |

## Context

The application has production-aware Django settings, database-backed asynchronous analysis jobs, a separate Next.js frontend and worker process, health endpoints, PostgreSQL usage limits, and CI. Provider-neutral API and frontend images and a single-host Compose example are now present. No hosting provider, domain, deployment credentials, or deployment cost budget is configured. The example uses an externally managed PostgreSQL service and does not create a public deployment.

TASK-001, TASK-002, TASK-024, and TASK-025 remain partially complete. TASK-001's Node.js 24 runtime is now exercised by hosted CI; its outstanding frontend advisory remediation remains tracked. TASK-002's local Compose persistence check remains outstanding. TASK-024 accessibility verification and TASK-025 independent evaluation-label review do not establish deployment infrastructure and must not be represented as complete.

## Objective

Run a secure, reachable instance of the frontend, Django API, PostgreSQL database, and asynchronous analysis worker in an authorized environment, with verified authentication, persistence, recovery, and operational behavior.

## Mandatory Scope

- Provide provider-neutral production container images and an example single-host Compose topology that requires an externally managed PostgreSQL service.
- Document release operations, secret injection, proxy requirements, backup and recovery evidence, health checks, and worker lifecycle.
- Deploy only to an existing authorized environment with a configured domain, credentials, and cost boundary.
- Verify the public browser, API, database persistence, session and CSRF behavior, worker processing, quota enforcement, monitoring, and recovery procedures against the selected environment.

## Optional Improvements

- Add provider-specific infrastructure-as-code after a hosting platform is selected and authorized.
- Add an external log, metrics, or alerting service after its cost and privacy controls are reviewed.

## Out of Scope

- Selecting or purchasing hosting, domain, managed database, or monitoring services without authorization.
- Public demo behavior; see TASK-033.
- Portfolio content; see TASK-034.
- Live LLM requests without separate authorization and a cost boundary.
- New application features, automated customer communication, or changes to support authorization contracts.

## Functional Requirements

| ID    | Requirement                                                                                                                                                                                         |
| ----- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| FR-01 | Production API and worker images use the production Django settings and a supported production WSGI server; the API does not use Django's development server.                                       |
| FR-02 | The production frontend is built as a minimal Next.js runtime image with its API origin explicitly supplied at build time; credentials are not embedded in browser-visible configuration.           |
| FR-03 | API, frontend, migration/release, and worker processes can be run separately against external PostgreSQL using explicit environment configuration.                                                  |
| FR-04 | Deployment runs reviewed migrations and support-role provisioning as explicit release steps; application startup does not apply schema changes automatically.                                       |
| FR-05 | The deployed browser can authenticate using the existing Django session and CSRF contracts, refresh while authenticated, and log out.                                                               |
| FR-06 | PostgreSQL data survives an application or worker restart and the selected host's backup and restore procedure is verified without risking production data.                                         |
| FR-07 | A synthetic, authorized analysis job can be queued, processed by the worker, polled, and rejected by configured quotas when exhausted; no live provider call is required for baseline verification. |
| FR-08 | Deployment exposes liveness and readiness checks through the approved routing boundary and provides documented recovery and rollback steps.                                                         |
| FR-09 | TLS, host allowlists, CORS/CSRF origins, proxy-header trust, cookies, secrets, and database TLS are verified against the actual deployment platform.                                                |

## Technical Requirements

- Keep PostgreSQL private; use a durable managed database or an explicitly verified persistent volume and backup policy.
- Run the web API, frontend, and analysis worker as separate processes. The current login-attempt throttle is process-local; run one API process or use a separately verified shared edge limiter.
- Use secure secret injection. Never commit deployment credentials, real `.env` files, API keys, or signing keys.
- Terminate TLS at a trusted edge. Trust forwarded scheme headers only when the edge overwrites them and the application cannot be reached through an untrusted proxy path.
- Use same-site frontend/API origins or a same-origin proxy so session cookies remain usable with `SameSite=Lax`; configure exact CORS and CSRF origins.
- Apply migrations and role provisioning as explicit, reviewed release operations. Do not start multiple migration processes concurrently.
- Keep LLM credentials and output/token limits aligned with TASK-028 controls. Do not infer monetary cost from token usage.
- Preserve the existing public API, role permissions, session authentication, asynchronous job contract, and human-review safeguards.
- Keep API and worker images non-root and avoid exposing PostgreSQL or internal service ports publicly.

## Data Contracts

There are no application API or database schema changes in this task. Deployment configuration consumes the variables in [production.env.example](../deployment/production.env.example), the existing health routes, and the API contracts in [endpoints](../api/endpoints.md). The frontend's `NEXT_PUBLIC_API_BASE_URL` is public build-time configuration and must contain only the API base URL.

## Edge Cases and Failure Behavior

- Missing credentials, invalid origins, weak secrets, invalid LLM configuration, and invalid PostgreSQL TLS settings must fail startup rather than silently fall back to development defaults.
- An unavailable database must fail readiness without exposing credentials or internal errors. Liveness must remain distinct from database readiness.
- A worker restart must leave queued jobs durable; expired leases and late provider results must follow the existing job contract.
- Migrations, role provisioning, or restore failure must stop the release and preserve the previous service version and database state.
- If provider access, domain, hosting authorization, or cost limits are absent, do not create external resources. Deliver provider-neutral preparation, retain Partially Completed status, and provide a precise operator checklist.
- Never test rollback or recovery by deleting, overwriting, or restoring over production data without a separately authorized procedure.

## Security Requirements

- Require HTTPS, secure session and CSRF cookies, exact allowed hosts and origins, PostgreSQL TLS verification, and least-privilege database credentials.
- Keep health diagnostics generic and prohibit public access to logs, worker internals, metrics snapshots, or database configuration.
- Do not seed fictional sample data or create administrator accounts automatically during deployment.
- Do not expose provider keys to the frontend. Do not make paid LLM requests during deployment verification.
- Do not enable multi-process API scaling until the process-local login throttle is replaced or protected by a verified shared edge limit.

## Acceptance Criteria

- [x] Provider-neutral API/worker and frontend images build reproducibly from immutable base-image digests and run as non-root users.
- [x] The deployment example defines API, frontend, worker, and an explicit migration/role-provisioning/static-collection operation without bundling a production database.
- [x] Production configuration, secret handling, TLS, origins, health checks, and process topology are documented and pass local configuration checks.
- [ ] A real authorized environment is reachable over HTTPS and the frontend-to-API session/CSRF flow is verified in a browser.
- [ ] PostgreSQL durability and restore behavior are verified for the selected host; migrations and release recovery are verified.
- [ ] A synthetic asynchronous analysis job is processed by the worker, polling succeeds, and quotas behave as configured without requiring a paid provider request.
- [ ] Operational health/logging and documented rollback/recovery procedures are verified.
- [x] Progress and roadmap retain Partially Completed and state the exact external blocker and actual evidence.

## Test Plan

- Build both production images from a clean checkout and verify non-root runtime identity.
- Render the deployment Compose example with synthetic non-secret settings; verify missing required variables fail clearly.
- Run Django production system checks, migration consistency, dependency checks, and backend regressions.
- Run frontend lint, formatting, typecheck, unit tests, and production build.
- In the authorized target, test health/readiness, HTTPS redirects, session cookie flags, CORS/CSRF, login, refresh, logout, and permission boundaries.
- With synthetic data and fake-provider operation, verify enqueue, worker processing, polling, quota rejection, worker restart, and durable records.
- Verify the selected host's database backup/restore and rollback procedure in a disposable environment before relying on it for production.
- Review logs for secret/customer-data leakage and inspect all public routes and exposed ports.

## Verification

| Check                   | Working directory | Command or procedure                                                                                                         | Expected result                                                                   |
| ----------------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- |
| Compose configuration   | Repository root   | `docker compose -f deployment.compose.example.yaml config --quiet` with synthetic values and a separate missing-variable run | Configuration validates with required values; missing required values fail.       |
| Image builds            | Repository root   | `docker compose -f deployment.compose.example.yaml build`                                                                    | API and frontend production images build.                                         |
| Backend checks          | `backend/`        | `python manage.py check --deploy`; `python -m pytest`                                                                        | Django checks and applicable backend regressions pass.                            |
| PostgreSQL verification | `backend/`        | `python manage.py check_database`; `python -m pytest -m postgres --ds=config.postgres_test_settings`                         | Database connectivity and isolated PostgreSQL tests pass.                         |
| Frontend checks         | `frontend/`       | `npm ci`; lint, format, typecheck, tests, and build scripts                                                                  | All configured frontend checks pass.                                              |
| Real deployment         | Selected host     | Browser and operational test plan above                                                                                      | Real URL, HTTPS, persistent database, worker, and recovery evidence are recorded. |

The real deployment gate cannot be replaced by Docker image builds, mocked tests, or local health checks.

## Verification completed in this environment

- Compose configuration rendered with synthetic values; a separate invocation
  without required variables exited non-zero as expected and named the missing
  configuration keys without exposing values.
- Backend and frontend production images built locally. The API container ran as
  UID/GID 10001 and passed its socket liveness check; the frontend ran as the
  non-root `node` user, became healthy, and returned HTTP 200 on loopback.
- The real provider API key is injected only into the worker. API and one-shot
  release processes receive a non-secret validation placeholder because the
  current production settings validate LLM configuration at startup. Compose
  validation confirmed this isolation.
- The worker and one-shot release service disable the API image's inherited TCP
  health probe; no worker heartbeat is currently implemented.
- Backend system, database, and migration checks passed. The database-free suite
  passed 764 tests; the PostgreSQL suite passed 368 tests. Frontend lint,
  formatting, typecheck, 89 tests, and production build passed. Ruff and
  dependency checks passed.
- Production Django deploy check returned the two documented opt-in HSTS
  warnings. No real host, domain, managed database, TLS proxy, browser session,
  backup/restore procedure, deployed worker, or public URL was available to
  verify. The task therefore remains Partially Completed.

### Render API preparation

The [Render guide](../deployment/render.md) documents a backend-only Web Service.
The default production database policy still selects `verify-full`. The explicit
Render internal profile requires encrypted PostgreSQL traffic to a guarded private
hostname format and leaves certificate identity to the confirmed network boundary.

Local verification passed 107 focused tests, 820 database-free tests, and 368
PostgreSQL tests using an isolated database. Python dependency checks, Ruff,
Django system checks, and migration consistency passed. The Docker smoke test
confirmed non-root Gunicorn, HTTP redirection, both health endpoints, and an
encrypted PostgreSQL connection to a synthetic self-signed fixture. Django's
deployment check reported the two existing HSTS opt-in warnings. No live Render
reachability, edge-header normalization, or real database target was verified.

## Documentation

- The [Render backend guide](../deployment/render.md) documents a backend-only option and the explicitly selected Render internal database TLS profile. Hosting and operational checks remain outstanding.

- Update the [deployment guide](../deployment/README.md), [setup](../development/setup.md), [troubleshooting](../development/troubleshooting.md), and [testing](../development/testing.md) with the actual container and operator workflows.
- Update the [roadmap](roadmap.md) and [progress tracker](progress.md) with the actual status and evidence.

## Dependencies and Follow-up Tasks

TASK-033 requires a verified hosting and data-isolation strategy, but remains a separate safe-demo task. TASK-034 documents only verified deployment facts. TASK-001 frontend dependency remediation and TASK-002 persistence verification remain tracked separately; TASK-002's production-host persistence/restore criterion must be satisfied for deployment completion. TASK-024 and TASK-025 do not block deployment but must remain accurately labeled in portfolio claims.

## Implementation Notes

The repository currently has no selected provider, deployment URL, deployment credential, or cost authorization. Container images and a provider-neutral Compose example can be prepared and verified locally, but they do not constitute a real deployment. Production settings currently validate a nonempty LLM key in every Django process. The Compose example limits the real provider credential to the worker and supplies a non-secret validation placeholder to the API and release command. This avoids distributing the provider key to processes that do not invoke the model, while preserving the existing settings contract.
