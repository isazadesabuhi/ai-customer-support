# Architecture overview

The monorepo holds two independently runnable applications. Next.js provides session sign-in, a role-protected conversations inbox, and read-only conversation details with message history. Django REST Framework serves the session authentication API and support APIs. Compose defines the PostgreSQL service. See the [API reference](../api/endpoints.md), [authentication architecture](authentication.md), [frontend architecture](frontend.md), [support data model](data-model.md), and [progress tracker](../tasks/progress.md).

Solid edges show implemented connections. Dashed edges show planned request flow.

```mermaid
flowchart TD
    Frontend["Next.js frontend"]
    Demo["Unauthenticated simulated demo"]
    Inbox["Authenticated conversations inbox"]
    Detail["Authenticated conversation detail"]
    Backend["Django REST Framework"]
    Accounts["Accounts API and Django sessions"]
    API["Conversation and message API"]
    AnalysisAPI["Authenticated message analysis API"]
    DraftAPI["Scoped draft edit and review API"]
    Worker["PostgreSQL analysis job worker"]
    Support["Support models and migrations"]
    Database["PostgreSQL 17"]
    Workflow["AI analysis workflow"]
    Safety["Standalone draft safety and quality checker"]
    Classifier["Customer message classifier"]
    Classify["Opt-in classification management command"]
    Analyzer["Sentiment and urgency analyzer"]
    Analyze["Opt-in analysis management command"]
    Draft["Customer response draft generator"]
    Generate["Opt-in draft management command"]
    Review["In-memory draft for human review"]
    Validation["Shared structured-output validation"]
    Monitoring["Structured logs, request IDs, health and aggregate snapshot"]
    LLM["LLM client and OpenAI adapter"]
    Check["Opt-in LLM management command"]
    Provider["OpenAI Responses API"]
    Frontend -.-> Backend
    Frontend --> Demo
    Frontend --> Inbox
    Inbox -->|"Session cookie, status filter, pagination"| API
    Inbox --> Detail
    Detail -->|"Session cookie, summary and message pages"| API
    Backend --> Accounts
    Backend --> API
    API -->|"Session and permissions"| Accounts
    Accounts --> Database
    API --> Support
    Support --> Database
    Backend --> AnalysisAPI
    AnalysisAPI -->|"Session and permissions"| Accounts
    AnalysisAPI -->|"Enqueue or poll"| Support
    Backend --> DraftAPI
    DraftAPI -->|"Session and permissions"| Accounts
    DraftAPI -->|"Edit or finalize a draft"| Support
    Worker --> Workflow
    Worker -->|"Claim jobs and save results"| Support
    Workflow --> Classifier
    Workflow --> Analyzer
    Workflow --> Draft
    Workflow --> Safety
    Workflow --> Review
    Classify --> Classifier
    Classifier --> LLM
    Classifier --> Validation
    Analyze --> Analyzer
    Analyzer --> LLM
    Analyzer --> Validation
    Generate --> Draft
    Draft --> LLM
    Draft --> Validation
    Draft --> Review
    Safety --> LLM
    Safety --> Validation
    Check --> LLM
    LLM --> Provider
    Backend --> Monitoring
    Worker --> Monitoring
```

Keeping the two applications in one Git repository lets a future change to an API contract include the server, client, tests, and documentation in one review. See the [initial architecture decisions](../decisions/README.md).

Classification, sentiment and urgency analysis, draft generation, and draft safety checks use the same LLM client and validation layer. A synchronous workflow runs these services in sequence and returns a draft for human review only when the safety check passes. See the [AI workflow](ai-pipeline.md), [LLM integration architecture](llm-integration.md), and [structured-output validation](structured-output-validation.md).

The backend also provides lightweight application observability through safe JSON events, request correlation, health/readiness routes, and a database-backed operator snapshot. See the [observability architecture](observability.md).

Provider-neutral production container images and a single-host Compose example separate the Next.js server, Django API, database-backed worker, and explicit release operation. The example expects an external PostgreSQL service, a trusted TLS proxy, and secret injection from the deployment environment. It has been built and smoke-tested locally but is not a public deployment. See the [deployment guide](../deployment/README.md).

The `/demo` route is independent from the authenticated APIs and uses fixed fictional fixtures with simulated outputs and in-memory review actions. It makes no provider or backend requests and is not currently hosted publicly. See the [safe demo specification](../tasks/TASK-033.md).
