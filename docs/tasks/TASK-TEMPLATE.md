# TASK-NNN — Task title

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase from the roadmap |
| Priority | Priority and, if relevant, a short rationale |
| Status | Not Started |
| Dependencies | Required task IDs or external prerequisites |
| Related documents | Links to relevant specifications, architecture, or API contracts |

## Context

Summarize current behavior and the problem this task addresses. Reference the existing contract or component where available.

## Objective

State what outcome this task delivers and why it matters to users or the system.

## Scope

- Components, operations, or behaviors included in this task.

## Out of Scope

- Related work excluded from this task. Link its roadmap entry or specification when available.

## Functional Requirements

| ID | Requirement |
| --- | --- |
| FR-01 | State the action, the applicable conditions, and the expected observable result. |
| FR-02 | Define another required behavior or integration outcome. |
| FR-03 | Define an observable behavior at a relevant boundary. |

Add or remove rows to fit the task. Keep requirement IDs stable for review and test references.

## Technical Requirements

Record the constraints that affect implementation. Cover applicable interfaces, models, API compatibility, dependencies, transactions, error handling, performance, authentication, authorization, and security. Reference established contracts and conventions where they already define the requirement.

## Data Contracts

Define changed request and response fields, types, required values, defaults, validation rules, and database constraints where applicable. Include representative payloads or link the existing contract.

## Edge Cases and Failure Behavior

Specify observable behavior for relevant invalid inputs, permission failures, conflicting operations, dependency outages, and provider errors. Include response codes, state changes, and retry or recovery behavior where they are part of the contract.

## Acceptance Criteria

- [ ] The specified outcome for FR-01 is observable and covered by the test plan.
- [ ] The specified failure or boundary behavior is observable and covered by the test plan.
- [ ] The required verification checks pass and affected documentation reflects the resulting behavior.

Replace these examples with task-specific outcomes and reference the relevant requirement IDs.

## Test Plan

Identify the scenarios, expected outcomes, and appropriate test level. Include unit, integration, security, regression, boundary, and concurrency cases as relevant. Use isolated PostgreSQL and fake LLM clients where applicable. See the [testing guide](../development/testing.md).

## Verification

List the required checks and their working directories. Include any required environment or manual verification conditions. Adapt the example row using commands from the [testing guide](../development/testing.md).

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Backend regression | `backend/` | `python -m pytest` | Required database-free tests pass |

## Documentation

List the API reference, architecture notes, developer guides, or decisions that need updates. Link existing documents where possible.

## Dependencies and Follow-up Tasks

Explain any non-obvious dependency or sequencing constraints. Identify follow-up work by roadmap ID when available.

## Implementation Notes

Record durable technical decisions or constraints that clarify the specification. Link an architecture decision record when one exists. Omit this section if there is nothing to add.
