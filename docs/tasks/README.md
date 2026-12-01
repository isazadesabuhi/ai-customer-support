# Task specifications and development workflow

| Document | Purpose |
| --- | --- |
| [Roadmap](roadmap.md) | Canonical registry for task IDs, objectives, phases, and current status. |
| [Progress tracker](progress.md) | Verification evidence, known limitations, and follow-up work. |
| [Specification template](TASK-TEMPLATE.md) | Engineering requirements, contracts, acceptance criteria, and a test plan for one task. |
| [TASK-001 — Monorepo and toolchain](TASK-001.md) | Foundation scope, supported runtimes, dependency security, and verification requirements. |
| [TASK-002 — Django and PostgreSQL](TASK-002.md) | Database configuration, application-role access, isolated integration tests, and persistence verification. |
| [TASK-025 — AI evaluation dataset](TASK-025.md) | Synthetic evaluation cases, annotation policy, and human adjudication status. |
| [Repository instructions](../../AGENTS.md) | Stable engineering rules for work in this repository. |
| [TASK-031 — Continuous integration](TASK-031.md) | Automated backend, frontend, dependency, and secret verification. |
| [TASK-032 — Deploy the application](TASK-032.md) | Production images, example release topology, deployment requirements, and verification gates. |

## Stage 1 — Specification

Create or revise a task specification only when requested. Confirm its ID, phase, original objective, status, and dependencies in the roadmap. Inspect the current code, interfaces, dependencies, tests, and relevant architecture before defining requirements. Use the [architecture overview](../architecture/overview.md) and [development conventions](../development/conventions.md) for established boundaries. Do not implement the task during specification.

Use the [specification template](TASK-TEMPLATE.md) to write `docs/tasks/TASK-NNN.md` and link it from the roadmap. State mandatory requirements separately from optional improvements. Define observable behavior, applicable security boundaries, failure and recovery cases, acceptance criteria, and verification evidence. Consider network and dependency failures, malformed inputs or responses, concurrency, unauthorized access, and state recovery where relevant. Link existing contracts instead of duplicating them. Record excluded work as follow-up tasks. Publishing a specification does not change implementation status.

## Stage 2 — Implementation

1. Read the selected specification. Inspect Git status, dependencies, relevant implementation, architecture, and existing tests. Resolve discrepancies against actual behavior before changing code.
2. Implement only the selected mandatory scope, preserving existing contracts unless the specification justifies a tested change. Add tests for its success paths, required failures, and relevant security, boundary, concurrency, or recovery behavior.
3. Verify each acceptance criterion with code, tests, or explicit evidence. Run required checks and relevant regressions from the [testing guide](../development/testing.md). Update affected documentation.
4. Record actual commands and results, including test counts, failed or skipped checks, environment limits, and unverified conditions. Do not infer unrun results. Tests passing does not by itself establish production readiness.
5. Set status consistently in the roadmap, task specification, and tracker. Use Completed only when required criteria and verification gates pass. Use Partially Completed or Blocked when required verification is prevented by an environment or dependency. Optional production hardening does not make a correctly scoped development task incomplete.
6. Report changes, evidence, and remaining issues, then stop. Do not start follow-up tasks, commit, or push unless requested.

## Stage 3 — Independent review

Prefer a fresh Codex session or an independently isolated reviewer context. If that is unavailable, clearly identify the review as same-session rather than independent. The reviewer must inspect the task specification, current Git diff, implementation, related code, and tests directly. The implementation report is context only, not evidence.

Review the change against the acceptance criteria and inspect relevant security and authorization boundaries, integration behavior, error handling, state transitions, concurrency, data integrity, and missing negative tests. Reproduce suspected defects where practical before changing code. Distinguish confirmed defects, missing acceptance criteria, operational limitations, and optional improvements. Fix confirmed in-scope defects and run the affected regressions. Do not implement unrelated future work or expand scope for speculative redesigns. Record unresolved findings and verification limits accurately. Optional production improvements do not automatically block completion of a correctly scoped development task.

## Record status and verification

| Status | When to use it |
| --- | --- |
| Not Started | Implementation has yet to begin. |
| In Progress | Implementation or verification is underway. |
| Completed | All required acceptance criteria are met and verification gates passed. |
| Partially Completed | Some work is delivered and implementation or required verification remains. |
| Blocked | A specific dependency prevents meaningful progress on the task. |

Record implementation and independent-review evidence separately where both have occurred. Include commands or manual procedures, actual results and test counts, failed, skipped, or unrun required checks, environment limits, known issues, and follow-up work. Never claim a review, test, or verification that did not occur. Keep detailed evidence in the tracker and summarize status in the roadmap.
