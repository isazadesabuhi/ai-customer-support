# Task specifications and development workflow

| Document | Purpose |
| --- | --- |
| [Roadmap](roadmap.md) | Canonical registry for task IDs, objectives, phases, and current status. |
| [Progress tracker](progress.md) | Verification evidence, known limitations, and follow-up work. |
| [Specification template](TASK-TEMPLATE.md) | Engineering requirements, contracts, acceptance criteria, and a test plan for one task. |
| [Repository instructions](../../AGENTS.md) | Stable engineering rules for work in this repository. |

## Write a specification

Create or revise specifications for TASK-019 through TASK-040 when requested. Confirm the task ID, phase, and original objective in the roadmap. Review the related implementation, interfaces, dependencies, and tests before defining the scope. Use the [architecture overview](../architecture/overview.md) and [development conventions](../development/conventions.md) for established boundaries.

Use the template to write `docs/tasks/TASK-NNN.md` and link it from the roadmap entry. Describe observable behavior, failure handling, applicable security constraints, and the evidence needed for acceptance. Link contracts and project conventions that already apply. Record related work as follow-up tasks. Publishing a specification by itself does not change task status.

## Implement and review one task

1. Read the selected specification. Inspect Git status, check dependencies, and review the relevant code and existing tests.
2. Compare the specification with current behavior. Identify missing requirements, document discrepancies, and preserve unrelated work.
3. Implement the scoped changes and add or update tests for the relevant acceptance criteria and regression risks.
4. Run the required [verification checks](../development/testing.md) and update the affected documentation. Review the diff against the specification, including security boundaries and compatibility where applicable.
5. Record the verification evidence and set the status in the roadmap and tracker. Keep any status shown in the selected specification aligned with the roadmap.
6. Summarize the changes, verification, and outstanding work. Stop after reporting the selected task. Commit and push only when explicitly requested.

## Record status and verification

| Status | When to use it |
| --- | --- |
| Not Started | Implementation has yet to begin. |
| In Progress | Implementation or verification is underway. |
| Completed | All required acceptance criteria are met and verification gates passed. |
| Partially Completed | Some work is delivered and implementation or required verification remains. |
| Blocked | A specific dependency prevents meaningful progress on the task. |

Record the commands or manual procedures used, actual results and test counts where available, and reasons for failed, skipped, or unrun required checks. Include the relevant environment, known limitations, and follow-up work. If an environment prevents required verification, record the missing gate and use Partially Completed or Blocked as appropriate. Keep detailed evidence in the tracker and summarize status in the roadmap.
