# TASK-013 — Implement AI Orchestration

## Task information

| Item | Value |
| --- | --- |
| Project | AI Customer Support Assistant |
| Phase | Phase 3 — AI Workflow |
| Priority | Critical |
| Prerequisites | TASK-007 through TASK-012 |
| Implementation status | Not Started |
| Next task | [TASK-014 — Create the AI Analysis Endpoint](TASK-014.md) |

## Objective

Connect classification, sentiment and urgency, draft generation, and draft safety checks in one synchronous application workflow. Accept a single customer message, run the existing stages in order, and return typed outcomes. Keep workflow order and failure handling in one place so the API can call it in TASK-014.

Before editing, inspect the [planned workflow](../architecture/ai-pipeline.md), published AI service contracts, and TASK-012 implementation. Resolve discrepancies in the brief before adding a public contract. Preserve unrelated changes and report the starting Git status.

## Scope

- Implement an orchestration service under the existing `ai` package with injected stage dependencies. Reuse the existing service implementations and provider configuration.
- Support a customer message, existing reply language and tone, and optional caller-verified business facts.
- Return an immutable workflow result in memory. Leave HTTP integration and persistence to TASK-014, conversation history to TASK-015, async execution to TASK-016, and approval to TASK-018.
- Keep the existing stage prompts and public interfaces compatible. Exclude model changes, frontend work, rule expansion, retrieval, and automatic customer contact.

## 1. Request and composition

Define a typed request with a nonblank customer message within the existing 10,000-character limit, `language` and `tone` using the draft service's allowed values, and optional verified context within its existing limit. Reuse input validation wherever practical. Reject invalid input before calling the first stage. Business context remains explicit evidence and travels only to the stages that need it. Keep prompt text, raw customer content, and provider configuration out of errors and routine logging.

Expose a small public entry point for the endpoint to call later. Provide a narrow composition path that can build the four stages with one configured client. Tests must be able to inject stage doubles and run the real composition against a fake provider. Provider configuration should stay lazy so Django startup, migrations, and unaffiliated tests need no credentials.

## 2. Workflow order

| Stage | Input | Output |
| --- | --- | --- |
| Classification | Target customer message | Category and explanation |
| Sentiment and urgency | Target customer message | Independent labels and explanations |
| Draft generation | Target, allowed language and tone, and optional verified facts | In-memory candidate that requires review |
| Draft safety | Target, candidate, language, and the same verified facts | Code-derived advisory outcome and findings |

Only proceed when the previous stage completes successfully. A candidate is eligible to appear in the normal result only after the checker returns `pass`. On `blocked` or `needs_review`, withhold candidate text and return an explicit advisory outcome with analysis and findings. A passing candidate still requires human review. A failing checker must leave the candidate inaccessible to downstream callers.

```mermaid
flowchart LR
    Input["Validated customer message"] --> Classify["Classify"]
    Classify --> Analyze["Analyze sentiment and urgency"]
    Analyze --> Draft["Generate candidate"]
    Draft --> Safety["Check candidate"]
    Safety -->|Pass| Review["Candidate for human review"]
    Safety -->|Flagged| Withhold["Analysis and findings, candidate withheld"]
    Classify -. failure .-> Fail["Typed workflow error"]
    Analyze -. failure .-> Fail
    Draft -. failure .-> Fail
    Safety -. failure .-> Fail
```

## 3. Result and failure contracts

- Preserve typed stage results and available normalized provider metadata. Retain per-stage usage values, including missing values. An absent token count means unknown.
- Add a code-owned stage identifier and cause category to workflow failures so the endpoint can distinguish configuration, retryable provider errors, and invalid upstream output. Preserve safe exception context for internal callers without serializing raw provider exceptions. A failure never becomes a normal outcome.
- Make at most four logical model calls on a successful run, one per stage. Allow local checker short circuits when appropriate. Reuse the existing per-request timeout and bounded retry policy. Exclude orchestration retries, repair calls, fallback model selection, and parallel execution.
- Document cumulative latency and cost. The workflow has no total-request deadline unless provided by an existing compatible interface. A stage failure stops all later stages.

## 4. Automated tests

- Use injected doubles to assert exact order, one call per stage, proper argument routing, and preservation of metadata and human-review semantics.
- Fail each stage in isolation and verify that later stages do not run. Cover provider timeouts, rate limits, invalid provider JSON, and absent optional metadata.
- Verify passing, blocked, and quality-only outcomes. Ensure a flagged or failed candidate cannot escape through the result, logs, or exception text.
- Run one integration test through the real stage constructors with a scripted fake LLM that supplies responses in sequence. Keep the production factory and adapter contracts intact.
- Verify validation failures make zero model calls. Exercise Unicode, configured bounds, zero database access, and no side effects. Tests must run without API credentials and real inference.

## 5. Verification and handoff

Run targeted orchestration tests, the full AI suite, database-free tests, and the isolated PostgreSQL regression suite. Run Django checks, migration synchronization, Ruff lint and formatting, dependency checks, and `git diff --check`. Follow the [verification commands](../development/testing.md). Describe actual test counts and blockers. Stop before TASK-014.

Update the workflow diagram, backend and testing documentation, and [progress tracker](progress.md). Explain stage ordering, fail-fast behavior, withheld drafts, cost, and human review. Keep the [roadmap](roadmap.md) status tied to verified implementation.

## Learning goals and completion report

Explain why stage services remain usable on their own, how dependency injection supports a testable workflow, and how sequential failures affect cost and latency. Walk through what happens when draft generation succeeds and the safety checker times out.

Report the public request and result, stage order and failure mapping, changed files, maximum call count, verification commands and results, remaining limitations, and the TASK-014 handoff.

### Definition of done

- [ ] The workflow invokes the four typed stages in order through existing interfaces.
- [ ] Only a passing check makes a candidate available for human review.
- [ ] Failures are typed, sanitized, and stop downstream work.
- [ ] No endpoint, model changes, persistence, or delivery is introduced.
- [ ] Deterministic tests and backend regressions pass and the handoff is documented.
