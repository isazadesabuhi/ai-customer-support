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

## Mandatory Scope

- Components, operations, and behaviors required to meet this task's objective.

## Optional Improvements

- Non-blocking improvements that may be considered if they directly support the task. Keep these out of completion gates unless promoted to mandatory scope with a clear rationale.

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

Record the constraints that affect implementation. Cover relevant interfaces, models, API compatibility, dependencies, transactions, error handling, performance, authentication, authorization, and security boundaries. Reference established contracts and conventions where they already define the requirement.

## Data Contracts

Define changed request and response fields, types, required values, defaults, validation rules, and database constraints where applicable. Include representative payloads or link the existing contract.

## Edge Cases and Failure Behavior

Specify observable behavior for relevant invalid inputs, permission failures, conflicting or concurrent operations, dependency or network outages, malformed responses, and provider errors. Include response codes, state changes, and retry or recovery behavior where they are part of the contract. Identify cases that do not apply to this task.

## Acceptance Criteria

- [ ] The specified outcome for FR-01 is observable and covered by the test plan.
- [ ] The specified failure or boundary behavior is observable and covered by the test plan.
- [ ] The required verification checks pass and affected documentation reflects the resulting behavior.

Replace these examples with task-specific outcomes and reference the relevant requirement IDs.

## Test Plan

Identify scenarios, expected outcomes, and appropriate test levels for mandatory acceptance criteria. Include unit, integration, security, regression, boundary, and concurrency cases as relevant. Cover success and failure paths, unauthorized access, malformed inputs, and recovery behavior where applicable. Use isolated PostgreSQL and fake LLM clients where appropriate. See the [testing guide](../development/testing.md).

## Verification

List required completion gates, their working directories, and any required environment or manual verification conditions. Identify optional checks separately. If a required check cannot run, the task status must reflect the missing gate. Adapt the example row using commands from the [testing guide](../development/testing.md).

| Check | Working directory | Command or procedure | Expected result |
| --- | --- | --- | --- |
| Backend regression | `backend/` | `python -m pytest` | Required database-free tests pass |

## Documentation

List the API reference, architecture notes, developer guides, or decisions that need updates. Link existing documents where possible.

## Dependencies and Follow-up Tasks

Explain non-obvious dependency or sequencing constraints. Identify follow-up work by roadmap ID when available. Do not make optional future work a completion requirement for this task.

## Implementation Notes

Record durable technical decisions or constraints that clarify the specification. Link an architecture decision record when one exists. Omit this section if there is nothing to add.
