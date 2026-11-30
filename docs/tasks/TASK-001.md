# TASK-001 — Initialize Monorepo, Toolchain, and Documentation

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 1 — Foundation |
| Priority | High |
| Status | In Progress |
| Dependencies | None |
| Related documents | [Roadmap](roadmap.md), [local setup](../development/setup.md), [troubleshooting](../development/troubleshooting.md), [CI](../development/ci.md) |

## Context

The repository contains a Django backend, a Next.js App Router frontend, PostgreSQL development infrastructure, automated checks, and project documentation. TASK-001 establishes the monorepo structure and reproducible development toolchain. The outstanding verification tracked in the progress history was a Node.js 24 runtime run and remediation of a moderate frontend development-dependency advisory.

## Objective

Provide a documented, reproducible foundation for frontend and backend development, including a supported runtime baseline and dependency installation process.

## Mandatory Scope

- Maintain separate `frontend/` and `backend/` packages with their own dependency manifests and established conventions.
- Document supported Node.js, npm, and Python versions and local setup steps.
- Keep credentials and machine-local configuration out of Git while providing safe example files.
- Keep dependency installation reproducible through the frontend lockfile and pinned Python requirements.
- Verify supported frontend runtime compatibility, application startup/build, and backend tooling.
- Resolve known frontend dependency vulnerabilities when a compatible supported update is available.

## Optional Improvements

- Revisit ESLint's major version when the Next.js configuration and its React, import, and accessibility plugins support the new major without peer incompatibilities.

## Out of Scope

- Database persistence verification tracked in TASK-002.
- Application features, deployment, accessibility certification, and AI quality evaluation tracked by later tasks.
- Forcing a major lint-tool upgrade solely to remove a deprecation warning when required plugins do not declare compatibility.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | A developer can follow the setup guide to install and run the frontend and backend using documented runtime versions. |
| FR-02 | The frontend lockfile supports clean, reproducible installation with `npm ci`. |
| FR-03 | Frontend dependencies contain no known vulnerabilities for which a compatible remediation is available. |
| FR-04 | Configuration examples and ignore rules do not commit real credentials or local environment files. |
| FR-05 | The documented toolchain and application commands pass the required frontend and backend checks. |

## Technical Requirements

- Use Node.js 24 LTS (24.22.3 or later 24.x) and npm 11 for frontend verification; do not change a developer's global runtime to satisfy this requirement.
- Keep the project’s existing Django, Next.js, TypeScript, ESLint, Prettier, Vitest, and Ruff architecture.
- Resolve the TypeScript ESLint dependency chain within the range declared by `eslint-config-next`; do not force incompatible overrides.
- Do not alter application behavior or introduce unrelated dependencies.

## Data Contracts

No application API, database model, or persisted-data contract changes are in scope.

## Edge Cases and Failure Behavior

- A registry or Docker-runtime failure must be recorded as an unverified check, not as a pass.
- A known advisory without a compatible fix must be documented with its dependency path and compatibility blocker.
- Do not claim Node.js 24 verification based on a different local runtime or a hosted CI run alone.

## Acceptance Criteria

- [x] Frontend lockfile installs using Node.js 24 and npm 11.
- [x] Frontend lint, formatting, typecheck, unit tests, production build, and server smoke checks pass on Node.js 24.
- [x] Fresh npm audit reports no unresolved vulnerabilities.
- [x] Backend dependency, lint, formatting, Django, migration, database-free, and PostgreSQL checks pass.
- [x] Setup and troubleshooting documentation reflects supported runtimes and resolved dependency status.
- [x] Task tracker and roadmap reflect the latest evidence without changing unrelated task statuses.
- [ ] Required GitHub Actions checks pass for the TASK-001 pull request, and the authorized merge conditions are satisfied.

## Test Plan

- Clean-install frontend from the lockfile on Node 24; run all package scripts used by CI, audit dependencies, and smoke-test both development and production servers.
- Run backend dependency checks, Ruff, Django checks, migration consistency, database-free tests, and PostgreSQL integration tests.
- Inspect the lockfile diff, npm dependency tree, Git ignore rules, and CI runtime matrix.

## Verification

Evidence for this verification is recorded in the [progress tracker](progress.md#task-001-verification-update-2026-11-30). Frontend checks use a disposable Node.js 24.22.3 container. Backend checks use the project’s existing Windows Python 3.12 virtual environment and PostgreSQL service.

## Documentation

- [Local setup](../development/setup.md)
- [Troubleshooting](../development/troubleshooting.md)
- [Progress tracker](progress.md)
- [Roadmap](roadmap.md)

## Dependencies and Follow-up Tasks

No implementation dependencies remain. TASK-002 retains a separate PostgreSQL persistence verification requirement. ESLint 9.39.5 is deprecated by its publisher; ESLint 10 is not currently declared compatible by the configured React, import, and JSX accessibility plugins, so a major migration remains a follow-up when the supported toolchain permits it.
