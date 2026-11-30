# TASK-002 — Configure Django and PostgreSQL

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 1 — Foundation |
| Priority | High |
| Status | Completed |
| Dependencies | [TASK-001](TASK-001.md) |
| Related documents | [Local setup](../development/setup.md), [testing guide](../development/testing.md), [troubleshooting](../development/troubleshooting.md), [database settings](../../backend/config/database.py), [Compose service](../../compose.yaml) |

## Context

The repository configures Django to use PostgreSQL and defines a PostgreSQL 17.12 Docker Compose service. The service uses a named data volume, an initialization script that provisions a non-superuser application role, a loopback-only host port, and a readiness check. Historical verification confirmed configuration validation but could not start Docker, leaving live role, migration, and persistence behavior unverified.

## Objective

Provide a reproducible local PostgreSQL environment for Django and verify that committed database data survives container stop/start and safe recreation while the application connects using its non-superuser role.

## Mandatory Scope

- Maintain the current PostgreSQL Compose service, non-empty credential requirements, loopback port binding, named volume, and readiness check.
- Configure Django with explicit PostgreSQL database, application role, password, host, and port values.
- Provision an application role without superuser privileges and with only the permissions needed by the application and isolated test database.
- Verify connectivity, migrations, valid and invalid authentication, and PostgreSQL integration tests.
- Verify actual committed synthetic data survives stopping and restarting the PostgreSQL container and recreating that container while retaining its named volume.
- Perform persistence verification in a uniquely named disposable Compose project and database; preserve all existing projects and volumes.

## Optional Improvements

- None. Production backups, restores, and hosted-database durability are covered by deployment work, including [TASK-032](TASK-032.md).

## Out of Scope

- Changes to support-domain models, migrations, APIs, or application behavior.
- Production deployment, backup/restore policy, or public database access.
- Destructive operations against the existing development database, any other project database, or their volumes.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | Docker Compose starts PostgreSQL 17.12 with required credentials, a persistent named volume, loopback-only host access, and a readiness check that verifies the configured application database. |
| FR-02 | Django requires nonempty PostgreSQL settings and connects through the application role rather than the container's bootstrap superuser. |
| FR-03 | The application role is not a superuser. Django's explicit PostgreSQL test settings target the reserved test database; the role has the `CREATEDB` capability required by Django's test database lifecycle. |
| FR-04 | Django can run a read-only connectivity query and apply or verify migrations on the isolated database; invalid credentials are rejected. |
| FR-05 | A committed synthetic record in the isolated database remains identical after service stop/start and container recreation with the named volume retained. |
| FR-06 | The existing development database, other Compose projects, and pre-existing volumes are unchanged by this verification. |

## Technical Requirements

- Use Docker Compose and the existing Django PostgreSQL backend; add no database framework or third-party dependency.
- Use a unique Compose project and application database for persistence testing. Verify container and volume ownership before stopping, recreating, or cleaning test resources.
- Do not use `docker compose down -v`, volume pruning, or database reset commands.
- Keep synthetic credentials process-local and out of logs, repository files, and reports.
- Preserve the reserved `test_ai_customer_support` database and explicit `config.postgres_test_settings` behavior.

## Data Contracts

No application data model or migration contract changes are expected. The persistence probe is a synthetic row in a disposable test-only table, outside the support schema, and is removed with its isolated test volume after verification.

## Edge Cases and Failure Behavior

- Missing or blank required connection variables must fail configuration validation.
- Wrong credentials must fail authentication without exposing the password or provider/driver details.
- Docker unavailability, port conflict, health-check failure, role initialization failure, migration failure, or a missing persistence probe prevents completion; retain the partial status and document the blocker.
- If a candidate Compose project, container, or volume already exists before the test, do not stop, recreate, or delete it. Select a different unique project name.
- If container recreation does not retain the verified named volume and record, stop before cleanup and investigate without touching pre-existing data.

## Acceptance Criteria

- [x] Compose resolves with the intended PostgreSQL version, loopback binding, required variables, readiness check, bootstrap role, and named volume.
- [x] The isolated service becomes healthy and Django connects to its database using a non-superuser application role.
- [x] A wrong-password connection is rejected; migrations apply and `makemigrations --check --dry-run` reports no model changes.
- [x] A committed synthetic row survives container stop/start and container recreation with the named volume preserved.
- [x] Existing customer-support and other project containers/volumes are unchanged.
- [x] Database-free and PostgreSQL regression suites, Django checks, Ruff, dependency checks, and required CI pass.
- [x] Documentation, roadmap, and progress tracker reflect the actual verification evidence.

## Test Plan

- Inspect Docker Compose project, container, port, and volume state before test setup; reject name/port collisions.
- Start PostgreSQL in a uniquely named project, wait for health, and query database, current role, superuser status, and database-creation privilege.
- Run Django connectivity, migrations, migration consistency, and a deliberately invalid-password connection check.
- Insert and commit one uniquely identifiable synthetic probe row; compare its exact values before and after Compose stop/start and `--force-recreate` of only the isolated service.
- Run the marked PostgreSQL suite against the isolated service and the database-free backend suite with isolated pytest temporary directories.
- Recheck original Compose project/container/volume identities and clean only resources whose Compose ownership labels match the disposable project.

## Verification

Run the commands from `backend/` using the existing virtual environment and the isolated service's process-local connection settings. Do not execute database-writing commands until the isolated database target has been confirmed.

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Backend quality | `backend/` | `python -m pip check`; `ruff check .`; `ruff format --check .` | No broken dependencies, lint findings, or formatting changes. |
| Django and database | `backend/` | `python manage.py check`; `python manage.py check_database`; `python manage.py makemigrations --check --dry-run` | Django checks pass, read-only PostgreSQL query succeeds, and no model changes are pending. |
| Backend tests | `backend/` | `python -m pytest -m "not postgres" -q`; `python -m pytest -m postgres --ds=config.postgres_test_settings -q` | Database-free and isolated PostgreSQL suites pass. |
| Persistence | repository root | Disposable Compose project stop/start and container-recreation procedure in the test plan | Exact synthetic probe row persists; original services and volumes remain unchanged. |
| Pull request and merge | GitHub | Required CI and post-merge check run | All required jobs pass; merge only when branch protection permits. |

## Verification evidence (2026-11-30)

The persistence check used a disposable Compose project named `task002-pg-persist-20261130`, PostgreSQL 17.12, host port 55439, and its own labeled named volume. The application role `task002_app` authenticated, was confirmed not to be a superuser, and had `CREATEDB` for the isolated integration-test database. An intentionally incorrect password was rejected. Django applied the existing migrations and `check_database` succeeded.

A synthetic row with identifier `task002-persistence-20261130` and contents `synthetic committed persistence marker` was committed to a test-only probe table. Its exact values were verified before shutdown, after `docker compose stop` followed by `start` and health readiness, and after `up -d --force-recreate --wait db`; the container ID changed while the same project-owned volume remained attached. The test project and its volume were then removed after checking their Compose ownership labels. The pre-existing AI Customer Support and Drawtrail Compose projects, containers, and volumes remained present and healthy.

Local verification passed: 764 database-free tests; 368 PostgreSQL tests; Django system, database connectivity, and migration consistency checks; Ruff lint and formatting; and `pip check`. PR #9's required CI run [46526381327](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/46526381327) passed all eight jobs. No frontend files or database models were changed. Post-merge CI remains a final repository workflow check.

## Documentation

- [Local setup](../development/setup.md)
- [Testing guide](../development/testing.md)
- [Troubleshooting](../development/troubleshooting.md)
- [Progress tracker](progress.md)
- [Roadmap](roadmap.md)

## Dependencies and Follow-up Tasks

TASK-001 is complete and merged. The remaining production durability, backup, and restore requirements remain part of TASK-032; this task verifies only local PostgreSQL persistence in an isolated disposable environment.

## Implementation Notes

Keep the existing running `ai-customer-support` and `drawtrail` Compose projects untouched. A disposable project with its own PostgreSQL container and named volume is the required test boundary.
