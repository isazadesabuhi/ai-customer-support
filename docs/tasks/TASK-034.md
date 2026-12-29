# TASK-034 — Create Portfolio Documentation

## Overview

| Item              | Value                                                                                                                                                           |
| ----------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Phase             | Phase 6 — Production and Portfolio                                                                                                                              |
| Priority          | Medium                                                                                                                                                          |
| Status            | Completed                                                                                                                                                       |
| Dependencies      | TASK-003–TASK-031; current demo work in TASK-033; accurate deployment status from TASK-032                                                                      |
| Related documents | [Specification workflow](README.md), [architecture overview](../architecture/overview.md), [deployment guide](../deployment/README.md), [TASK-033](TASK-033.md) |

## Context

The root README is the entry point for portfolio reviewers. The local TASK-033 demo is available on `main` through [PR #6](https://github.com/isazadesabuhi/ai-customer-support/pull/6). TASK-032 deployment and TASK-033 public hosting remain pending. The portfolio should link to the current engineering records for verification details.

## Objective

Present the implemented application as a technically credible full-stack and AI portfolio project, with enough overview for a reviewer to understand the problem, architecture, safety boundaries, local setup, verification evidence, and current limitations.

## Mandatory Scope

- Rewrite the root README as the project landing page for technical and portfolio readers.
- Add a focused portfolio engineering overview that links to authoritative architecture and setup references.
- Explain the frontend, Django APIs, PostgreSQL domain and job data, session authentication, asynchronous workflow, AI services, draft review, rate controls, and monitoring.
- Include a maintainable text-based architecture diagram.
- Document local setup, deployment preparation, demo access, verification references, known limitations, and roadmap.
- Link to verified repository documents and commands; state when deployment, demo hosting, accessibility, or AI accuracy are unverified.

## Optional Improvements

- Add genuine application screenshots after real-browser capture is available.
- Add the verified public demo and deployment links after those services exist.

## Out of Scope

- Application behavior, API, database, or infrastructure changes.
- Deploying or publishing the demo.
- Creating screenshots from a mockup or representing simulated results as live AI.
- Claims of production use, model accuracy, performance, or certification without evidence.

## Functional Requirements

| ID    | Requirement                                                                                                                                                                               |
| ----- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| FR-01 | The root README explains the project problem, intended users, implemented capabilities, and technology stack.                                                                             |
| FR-02 | The architecture description and diagram match the current code, including the asynchronous worker and human review boundary.                                                             |
| FR-03 | Documentation explains authentication and role permissions, PostgreSQL persistence, AI stages, prompt/output safeguards, quota controls, and monitoring at a portfolio-appropriate level. |
| FR-04 | Setup, testing, architecture, API, deployment, sample-data, and roadmap links point to existing documentation.                                                                            |
| FR-05 | Demo and deployment information distinguishes local or prepared artifacts from a hosted, verified public service.                                                                         |
| FR-06 | Limitations and future work include unresolved accessibility verification, evaluation annotation review, live AI accuracy, and hosting where applicable.                                  |
| FR-07 | The documentation contains no credentials, private customer data, fabricated URLs, unsupported metrics, screenshots presented as real captures, or unverified production claims.          |

## Technical Requirements

- Documentation must reflect the current task status and actual implementation on the task branch.
- Reuse the architecture and development guides as the source of technical detail rather than duplicating implementation-level contracts.
- Keep portfolio prose readable and link deeper technical references.
- No application dependencies, models, migrations, or runtime settings change.

## Data Contracts

No software data contract changes. The documentation must describe existing contracts, including the authenticated session/API boundary, persisted analysis-job results, and pending drafts requiring human review, without implying that review sends a customer message.

## Edge Cases and Failure Behavior

- If a public deployment or demo URL is unavailable, state that it is unavailable; do not use localhost as a public link.
- If test evidence predates the current changes, identify its scope and date rather than presenting it as current-head verification.
- If a screenshot or real-browser observation is unavailable, omit screenshots and disclose the verification gap.
- If a task remains partially complete, preserve its status and outstanding criteria.

## Acceptance Criteria

- [x] Root README provides an accurate portfolio-oriented overview and working links to setup, API, architecture, sample data, deployment, task status, and the local demo route.
- [x] A portfolio engineering document provides a concise architecture diagram and explains major engineering choices with links to source documentation.
- [x] Descriptions match the current implementation and preserve the human approval/no-send boundary.
- [x] No public deployment/demo URL, live accuracy, performance result, user count, certification, or production usage is invented.
- [x] TASK-001 and TASK-002 local verification, TASK-024 browser work in review, and TASK-025, TASK-032, and TASK-033 limitations are accurately represented.
- [x] All local Markdown links resolve and changed Markdown passes whitespace checks.
- [x] Task-specific frontend or backend behavior is not changed.
- [x] Required GitHub Actions checks pass, and the existing [PR #7](https://github.com/isazadesabuhi/ai-customer-support/pull/7) is merged into `main` and verified there.

## Test Plan

- Review every README and portfolio statement against the current architecture and tracker.
- Validate local Markdown link paths and anchors in the changed documents and parse the Mermaid diagram.
- Inspect for accidentally included credentials, private values, broken local links, localhost links presented as public, and unsupported claims.
- Run `git diff --check`.
- Application test suites are not required because runtime code is unchanged; do not claim new behavior verification from a documentation-only change.

## Verification

| Check                    | Working directory  | Command or procedure                                          | Expected result                                                   |
| ------------------------ | ------------------ | ------------------------------------------------------------- | ----------------------------------------------------------------- |
| Documentation links      | Repository root    | Resolve local link paths and GitHub heading anchors           | Every local target and anchor exists                              |
| Architecture diagram     | Portfolio overview | Parse and render the Mermaid flowchart                        | The effect of each component and connection is readable           |
| Claim and privacy review | Repository root    | Review README and portfolio overview against code and tracker | Claims have traceable references; no secrets or unverified claims |
| Diff whitespace          | Repository root    | `git diff --check`                                            | No whitespace errors                                              |

## Verification results

- A Markdown-it and GitHub Slugger check resolved 169 local links, including 37 anchor links, across the six changed Markdown files.
- Mermaid CLI 11.17.1 rendered the portfolio flowchart to an SVG using Chromium.
- Prettier checked the root README, the engineering overview, and this specification. `git diff --check` passed, and the proposed diff against `origin/main` contains six Markdown files.
- An independent technical review verified the demo, authorization, AI workflow, quotas, and draft review against the current code. The resulting edits clarify which app enforces support permissions, how verified facts can reach the AI services, and the merge history for TASK-033.
- [PR #7 CI run 46692508593](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/46692508593) failed the aggregate check on the inherited `cross-spawn` advisory. The portfolio PR was subsequently merged, and `001fe6a` is an ancestor of `main`. [PR #13](https://github.com/isazadesabuhi/ai-customer-support/pull/13) fixed the dependency. The later [main-branch CI run 51864614926](https://github.com/isazadesabuhi/ai-customer-support/actions/runs/51864614926) passed all checks with the portfolio documentation on the branch.
- The 2026-12-26 follow-up resolved 179 local links, including 42 Markdown anchors, across five Markdown files. Mermaid rendered the updated 20-node flowchart in Chromium. The standalone Mermaid CLI attempt timed out. Prettier and `git diff --check` passed. The follow-up changes documentation only.

## Documentation

- Rewrite `README.md`.
- Add `docs/portfolio/README.md`.
- Update `docs/README.md`, `docs/tasks/roadmap.md`, and `docs/tasks/progress.md`.

## Dependencies and Follow-up Tasks

TASK-033's local implementation is merged. Its hosted demo URL depends on separate public release verification. TASK-032 has production container and release configuration, with an authorized host and platform verification still pending. TASK-024 and TASK-025 may remain partially complete while the portfolio accurately describes their evidence and limitations.

## Implementation Notes

The portfolio uses a text-based architecture diagram and links to dated implementation evidence. Screenshots are optional and can be added after capture against the running application.
