# TASK-031 — Configure Continuous Integration

## Overview

| Item              | Value                                                                                                                           |
| ----------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| Phase             | Phase 6 — Production and Portfolio                                                                                              |
| Priority          | High                                                                                                                            |
| Status            | Completed                                                                                                                       |
| Dependencies      | TASK-001 through TASK-030; TASK-030 production configuration                                                                    |
| Related documents | [Task workflow](README.md), [testing guide](../development/testing.md), [CI guide](../development/ci.md), [roadmap](roadmap.md) |

## Context

The repository has pinned Python requirements, an npm lockfile, database-free tests, PostgreSQL-marked integration tests, and frontend quality scripts. CI was not configured on `main`, so pull requests did not receive automated verification.

## Objective

Run reproducible backend and frontend checks on pull requests targeting `main` and on updates to `main`. Detect dependency vulnerabilities and committed secrets without exposing credentials or invoking paid AI services.

## Mandatory Scope

- Add GitHub Actions workflows using least-privilege permissions and immutable action references.
- Verify backend lint, formatting, Django configuration, database-free tests, and PostgreSQL migration consistency and integration tests.
- Verify frontend locked installation, lint, formatting, typechecking, tests, production build, and dependency advisories.
- Audit pinned Python dependencies and scan repository history for secrets.
- Document the checks, their limits, and branch-protection setup.

## Optional Improvements

- Require the stable `CI / All checks` status in repository branch protection when repository administration access permits it.

## Out of Scope

- Automated deployment or release publishing; see TASK-032.
- Paid LLM calls, hosted AI evaluation, and production data access.
- Automatically changing dependency versions to resolve advisories.

## Functional Requirements

| ID    | Requirement                                                                                                                                                                                    |
| ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| FR-01 | A pull request targeting `main` runs backend, frontend, dependency-audit, and secret-scan jobs. Changes pushed to `main` and manual dispatch also run verification.                            |
| FR-02 | Backend checks install the pinned development requirements, run Ruff lint and formatting checks, Django system checks, and database-free tests on supported Python versions.                   |
| FR-03 | A PostgreSQL service runs database connectivity, migration consistency, and the `postgres`-marked integration suite using isolated test settings.                                              |
| FR-04 | Frontend checks use the committed lockfile and run lint, formatting, typecheck, tests, production build, and npm vulnerability audit on the documented Node.js baseline.                       |
| FR-05 | CI performs a Python dependency audit and secret scan. A finding or failed required check produces a failing job.                                                                              |
| FR-06 | CI uses fake LLMs and synthetic database credentials. No provider secret is required, and no paid provider request or deployment is performed.                                                 |
| FR-07 | CI cancellation and permissions are scoped so stale runs may be cancelled and workflows receive read-only repository access except where a specific action requires less or additional access. |
| FR-08 | An aggregate `CI / All checks` status fails unless every backend, frontend, dependency-audit, and secret-scan job succeeds, allowing one stable branch-protection check.                       |

## Technical Requirements

- Use GitHub Actions with `pull_request` (not `pull_request_target`) for untrusted contribution code.
- Pin third-party actions to full commit SHAs and document the corresponding release tags.
- Use `npm ci` and the pinned backend requirements; do not rewrite lockfiles during CI.
- Use an isolated PostgreSQL service and the project's `config.postgres_test_settings`.
- Do not expose secrets to pull-request jobs. Use synthetic, job-local PostgreSQL credentials.
- Keep deployment credentials and deployment jobs out of this task.
- Workflow checks are only enforced before merge if repository branch protection requires the `CI / All checks` status. Workflow configuration alone cannot enable that repository setting.

## Data Contracts

No application API, database schema, or runtime configuration contract changes. CI consumes existing `backend/requirements/dev.txt`, `frontend/package-lock.json`, Python test settings, npm scripts, and PostgreSQL test marker.

## Edge Cases and Failure Behavior

- Dependency registry outages, audit service outages, unavailable hosted runtimes, failing tests, or unhealthy PostgreSQL must fail or visibly fail the relevant CI job; they must not be reported as passing.
- Audit findings block CI according to each scanner's configured severity policy. Existing lower-severity findings remain visible and tracked; the workflow must not claim a clean audit if advisories are present.
- Pull requests must not receive write-capable tokens or repository secrets.
- PostgreSQL tests must use the dedicated test database and not any production database.

## Acceptance Criteria

- [x] PRs targeting `main` trigger the documented CI workflow; main pushes and manual dispatch are supported.
- [x] Backend checks pass on supported Python versions, including DB-free tests, Ruff, Django checks, and migration checks.
- [x] PostgreSQL connectivity and marked integration tests pass against an isolated service.
- [x] Frontend lint, formatting, typecheck, tests, production build, and dependency audit execute and pass at the documented Node.js version.
- [x] Python dependency audit and secret scanning execute successfully.
- [x] Workflow permissions are minimal, actions are SHA-pinned, and CI has no paid LLM calls or deployment steps.
- [x] The stable aggregate status is published; its branch-protection enforcement is documented as unverified because repository settings are inaccessible to the connected integration.
- [x] Documentation records actual run results, known advisories, and unverified repository settings.

## Test Plan

- Run actionlint or an equivalent workflow syntax validator locally, then validate the actual GitHub Actions run on the pull request.
- Exercise database-free tests across the supported Python matrix and PostgreSQL integration tests on the project's supported PostgreSQL image.
- Confirm all frontend scripts and dependency audits execute from a clean locked install.
- Confirm a PR run does not require provider credentials and does not perform external LLM inference.
- Review Actions token permissions, triggers, action references, job outputs, cancellation behavior, and secret exposure.

## Verification

Required commands run in GitHub Actions from their respective app directories:

| Check                 | Command                                                                                                                                    |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Backend quality       | `ruff check .`; `ruff format --check .`                                                                                                    |
| Django                | `python manage.py check`                                                                                                                   |
| Backend database-free | `python -m pytest -m "not postgres" -q`                                                                                                    |
| PostgreSQL            | `python manage.py check_database`; `python -m pytest -m postgres --ds=config.postgres_test_settings -q`                                    |
| Migration consistency | `python manage.py makemigrations --check --dry-run` against the PostgreSQL service                                                         |
| Frontend              | `npm ci`; `npm run lint`; `npm run format:check`; `npm run typecheck`; `npm run test:run`; `npm run build`; `npm audit --audit-level=high` |
| Python dependencies   | `pypa/gh-action-pip-audit` against `backend/requirements/dev.txt`                                                                          |
| Secrets               | Gitleaks full-history scan, with pull-request comments and artifact uploads disabled                                                       |

Task completion requires an actual successful GitHub Actions run for this change. A local workflow syntax check alone is insufficient.

## Documentation

- [CI guide](../development/ci.md) describes triggers, jobs, local equivalents, security, and branch-protection limits.
- [Testing guide](../development/testing.md) links the CI workflow to local verification.
- Update the [roadmap](roadmap.md) and [progress tracker](progress.md) with actual results.

## Dependencies and Follow-up Tasks

TASK-032 depends on the completed production configuration and CI baseline. Deployment automation remains out of scope. TASK-001's Node.js 24 verification and dependency remediation remain tracked separately; TASK-031 uses the documented Node.js 24 version and reports audits accurately.

## Implementation Notes

GitHub Actions workflows can publish statuses but cannot make their own statuses mandatory merge checks. Required-check policy is a repository-level setting and must be verified separately.

## Hosted Verification

PR #4 was verified by GitHub Actions run [46486559281](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/46486559281) on 2026-11-30. All eight jobs passed: backend database-free tests on Python 3.12, 3.13, and 3.14; PostgreSQL 17 integration; backend dependency audit; frontend Node.js 24 checks; secret scan; and the aggregate `CI / All checks` job.

The final run reported 764 passed and 368 deselected in each Python database-free matrix job, 368 passed and 764 deselected in PostgreSQL, and 89 frontend tests across 11 files. Python dependency audit reported no known vulnerabilities. The frontend audit passed its configured high-severity threshold while continuing to report seven moderate findings in the tracked development dependency tree. No provider credentials or paid LLM calls were used.

Two CI defects found during verification were corrected: the `actions/setup-python@v6.2.0` pin was fixed to the official release SHA, and the PostgreSQL job now provisions a non-superuser application role for its integration test. The Python pin for `idna` was updated from 3.11 to 3.15 after the audit identified a published advisory. The repository integration cannot read branch protection settings (HTTP 403); required-check enforcement therefore remains unverified and is documented in the [CI guide](../development/ci.md#merge-protection).
