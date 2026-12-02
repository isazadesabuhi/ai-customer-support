# Project roadmap

This is the canonical task registry. Task status reflects the verified state of the repository.

Allowed statuses are Not Started, In Progress, Completed, Partially Completed, and Blocked.

## Phase 1 — Foundation

| Task | Description | Status |
| --- | --- | --- |
| [TASK-001](TASK-001.md) | Initialize monorepo, toolchain, and documentation. | Completed |
| [TASK-002](TASK-002.md) | Configure Django and PostgreSQL. | Completed |
| TASK-003 | Design customer support data models. | Completed |
| TASK-004 | Implement conversation REST APIs. | Completed |
| TASK-005 | Implement authentication and authorization. | Completed |
| TASK-006 | Create sample customer support data. | Completed |

## Phase 2 — LLM Fundamentals

| Task | Description | Status |
| --- | --- | --- |
| TASK-007 | Integrate the LLM API. | Completed |
| TASK-008 | Implement customer message classification. | Completed |
| TASK-009 | Implement sentiment and urgency detection. | Completed |
| TASK-010 | Add structured output validation. | Completed |
| TASK-011 | Implement AI response generation. | Completed |
| [TASK-012](TASK-012.md) | Implement AI response checking. | Completed |

## Phase 3 — AI Workflow

| Task | Description | Status |
| --- | --- | --- |
| [TASK-013](TASK-013.md) | Implement AI orchestration. | Completed |
| [TASK-014](TASK-014.md) | Create the AI analysis endpoint. | Completed |
| [TASK-015](TASK-015.md) | Add conversation context. | Completed |
| [TASK-016](TASK-016.md) | Implement asynchronous AI processing. | Completed |
| [TASK-017](TASK-017.md) | Store AI execution and usage metadata. | Completed |
| [TASK-018](TASK-018.md) | Add draft approval and editing APIs. | Completed |

The [TASK-012 through TASK-018 audit](progress.md#task-012-through-task-018-audit) records the current verification and links the workflow corrections to their original task scope.

## Phase 4 — Frontend

| Task | Description | Status |
| --- | --- | --- |
| [TASK-019](TASK-019.md) | Implement frontend authentication. | Completed |
| [TASK-020](TASK-020.md) | Build the conversations inbox. | Completed |
| [TASK-021](TASK-021.md) | Build the conversation detail page. | Completed |
| [TASK-022](TASK-022.md) | Build the AI analysis panel. | Completed |
| [TASK-023](TASK-023.md) | Build the AI draft editor. | Completed |
| [TASK-024](TASK-024.md) | Improve accessibility and usability. | Partially Completed |

TASK-024 has browser/axe, keyboard-flow, responsive, and 200% demo zoom evidence recorded. Screen-reader announcement verification remains outstanding; see [progress](progress.md#task-024-follow-up-accessibility-verification).

## Phase 5 — Quality and Security

| Task | Description | Status |
| --- | --- | --- |
| [TASK-025](TASK-025.md) | Create an AI evaluation dataset. | Partially Completed |
| [TASK-026](TASK-026.md) | Implement automated AI evaluations. | Completed |
| [TASK-027](TASK-027.md) | Test prompt injection and unsupported responses. | Completed |
| [TASK-028](TASK-028.md) | Implement rate limiting and cost controls. | Completed |
| [TASK-029](TASK-029.md) | Add application monitoring. | Completed |

## Phase 6 — Production and Portfolio

| Task | Description | Status |
| --- | --- | --- |
| [TASK-030](TASK-030.md) | Prepare production configuration. | Completed |
| [TASK-031](TASK-031.md) | Configure CI/CD. | Completed |
| [TASK-032](TASK-032.md) | Deploy the application. | Partially Completed |
| [TASK-033](TASK-033.md) | Create a safe public demonstration. | Partially Completed |
| [TASK-034](TASK-034.md) | Create portfolio documentation. | Partially Completed |

## Phase 7 — Advanced Features

| Task | Description | Status |
| --- | --- | --- |
| TASK-035 | Implement document upload and ingestion. | Not Started |
| TASK-036 | Implement knowledge-base vector search. | Not Started |
| TASK-037 | Implement RAG-powered responses. | Not Started |
| TASK-038 | Add authorized customer/order lookup tools. | Not Started |
| TASK-039 | Build the AI quality dashboard. | Not Started |
| TASK-040 | Add multi-company SaaS capabilities. | Not Started |
