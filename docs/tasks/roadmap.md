# Project roadmap

This is the canonical task registry. Task status reflects the verified state of the repository.

Allowed statuses are Not Started, In Progress, Completed, Partially Completed, and Blocked.

Active product scope: **AI Customer Support and the embeddable AI Chatbot only**. Knowledge, email, integrations and shared SaaS capabilities support these two products; standalone document automation, sales automation, logistics operations, general workflow automation and voice agents are excluded. Existing IDs and statuses remain unchanged. Follow the displayed roadmap order (new follow-up IDs are inserted after the prerequisites they extend); see the commercial delivery plan before selecting a task.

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

TASK-024 has browser/axe, keyboard-flow, responsive, and native 200% zoom evidence for the inbox, draft editor and approval result. Screen-reader announcements and remaining contrast checks are open. See [verification evidence](progress.md#task-024-native-zoom-verification-2027-01-02).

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
| [TASK-034](TASK-034.md) | Create portfolio documentation. | Completed |

## Phase 7 — Advanced Features

| Task | Description | Status |
| --- | --- | --- |
| [TASK-035](TASK-035.md) | Implement document upload and ingestion. | Completed |
| [TASK-036](TASK-036.md) | Implement knowledge-base vector search. | Completed |
| [TASK-037](TASK-037.md) | Implement RAG-powered responses. | Completed |
| [TASK-038](TASK-038.md) | Add authorized customer/order lookup tools with a verified customer identity boundary. | Completed |
| [TASK-039](TASK-039.md) | Build the AI quality and customer support performance dashboard. | Completed |
| [TASK-040](TASK-040.md) | Add multi-company SaaS capabilities. | Completed |
| [TASK-066](TASK-066.md) | Implement automatic language detection and end-to-end multilingual support. | Completed |
| [TASK-067](TASK-067.md) | Implement AI conversation summarization. | Completed |
| [TASK-068](TASK-068.md) | Implement complete customer profile management and conversation history views. | Completed |
| [TASK-069](TASK-069.md) | Build the knowledge-base management interface. | Completed |
| [TASK-070](TASK-070.md) | Extend knowledge ingestion to PDF and DOCX documents. | Completed |
| [TASK-071](TASK-071.md) | Implement semantic embedding search and improve knowledge retrieval. | Completed |

## Phase 8 — Customer Communication and Ticket Management

| Task | Description | Status |
| --- | --- | --- |
| [TASK-041](TASK-041.md) | Introduce a unified communication channel architecture. | Completed |
| [TASK-042](TASK-042.md) | Implement conversation assignment, escalation, and resolution. | Completed |
| [TASK-043](TASK-043.md) | Implement incoming email integration. | Completed |
| [TASK-044](TASK-044.md) | Implement outgoing email delivery and delivery tracking. | Completed |
| [TASK-045](TASK-045.md) | Automatically analyze incoming customer messages. | Completed |
| [TASK-046](TASK-046.md) | Implement configurable automation and human approval rules. | Completed |

## Phase 9 — Embeddable Chatbot

| Task | Description | Status |
| --- | --- | --- |
| [TASK-047](TASK-047.md) | Implement a public chatbot API, visitor sessions, and verified customer identity. | Completed |
| [TASK-048](TASK-048.md) | Build the embeddable JavaScript chatbot widget. | Completed |
| [TASK-049](TASK-049.md) | Implement chatbot appearance, behavior, and language configuration. | Completed |
| [TASK-050](TASK-050.md) | Implement multilingual, RAG-powered chatbot responses with authorized business data. | Completed |
| [TASK-051](TASK-051.md) | Implement real-time messaging and human takeover. | Completed |
| [TASK-052](TASK-052.md) | Harden chatbot security, domain restrictions, and abuse prevention. | Completed |
| [TASK-053](TASK-053.md) | Build chatbot analytics. | Completed |
| [TASK-072](TASK-072.md) | Implement customer satisfaction feedback and reporting. | Completed |

## Phase 10 — Business Integrations

| Task | Description | Status |
| --- | --- | --- |
| [TASK-054](TASK-054.md) | Build a reusable external integration framework. | In Progress |
| TASK-055 | Implement WooCommerce order lookup and chatbot installation. | Not Started |
| TASK-056 | Implement Shopify order lookup and chatbot installation. | Not Started |
| TASK-057 | Build a WordPress chatbot plugin. | Not Started |
| TASK-058 | Implement CRM and helpdesk integrations. | Not Started |
| TASK-059 | Implement integration webhooks and monitoring. | Not Started |

## Phase 11 — Commercial Launch

| Task | Description | Status |
| --- | --- | --- |
| [TASK-060](TASK-060.md) | Implement company registration and onboarding. | Completed |
| [TASK-061](TASK-061.md) | Implement subscription plans and billing. | Partially Completed |
| [TASK-062](TASK-062.md) | Track company-level AI usage and cost. | Completed |
| [TASK-063](TASK-063.md) | Implement data retention and privacy controls. | Partially Completed |
| TASK-064 | Perform production security and performance audit. | Not Started |
| TASK-065 | Deploy a pilot for one customer and gather feedback. | Not Started |

## Phase 12 — Customer-specific support follow-up

| Task | Description | Status |
| --- | --- | --- |
| TASK-073 | Add authorized shipment/carrier tracking for customer inquiries (customer-specific follow-up). | Not Started |

TASK-073 is a conditional, client-specific support extension. It is not required for a pilot that excludes shipment tracking.

The [commercial delivery plan](commercial-delivery-plan.md) defines sequencing, initial scope, dependencies, and release gates for the extension. These are roadmap entries, not approved implementation specifications. Create one detailed task specification at a time using the [task workflow](README.md).
