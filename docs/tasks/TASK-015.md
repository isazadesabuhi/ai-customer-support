# TASK-015 — Add Conversation Context

## Task information

| Item | Value |
| --- | --- |
| Project | AI Customer Support Assistant |
| Phase | Phase 3 — AI Workflow |
| Priority | High |
| Prerequisites | TASK-004, TASK-005, TASK-010 through TASK-014 |
| Implementation status | Completed |
| Next task | [TASK-016 — Implement Asynchronous AI Processing](TASK-016.md) |

## Objective

Give the existing AI analysis workflow a bounded history of messages that came before the target customer message. Use prior turns to resolve references such as “that replacement” while keeping the target message, verified business facts, and developer instructions distinct.

Before editing, inspect the implemented TASK-013 workflow and TASK-014 endpoint, the [support data model](../architecture/data-model.md), stable message ordering in the [API reference](../api/endpoints.md), and the existing [draft grounding rules](../architecture/draft-generation.md). Check Git status and confirm the current replay and authorization behavior.

## Scope

- Load a small history from the same authorized conversation for the existing analysis endpoint.
- Pass an immutable, provider-independent history to the AI workflow and its stages. Retain existing single-message behavior for callers without history.
- Keep authentication, CSRF, URL structure, public API payloads, response shape, status codes, and persistence semantics compatible with TASK-014.
- Exclude new endpoints or fields, schema changes, cross-conversation retrieval, embedding search, RAG, business lookup tools, historical summarization with additional LLM calls, and reanalysis of existing records.

## 1. Context selection contract

- Use the authorized target message as the upper boundary. Select messages in the same conversation strictly earlier than its `(created_at, id)` ordering key. Exclude the target and later turns, including later turns with the same timestamp.
- Select customer and human-agent turns only. Exclude system messages, raw prompts, drafts, analysis results, customer profile fields, and unrelated conversations. Select only fields required for query ordering and the final context.
- Retrieve up to the six latest eligible turns using a bounded, explicit database order. Fit a recent suffix of whole turns into a combined 4,000-character content budget. Prefer the newest turns. If a turn does not fit, stop extending the suffix. Keep the final sequence chronological. A newest turn exceeding the entire budget yields an empty history.
- Keep the target message separate and preserve it in full within its existing length limit. Preserve the original wording of all included turns. Document that JSON escaping and role labels add serialization overhead beyond the content budget.
- Reuse the conversation and message indexes. Avoid full-history scans in application memory and per-message queries. Short-circuit before history lookup when TASK-014 returns an existing result without rerunning the workflow.

## 2. Data contract and trust

Define a small immutable turn representation with an explicit sender label and plain-text content. The loader hands off an ordered tuple. Identifiers, timestamps, and customer profile fields stay outside the prompt as separate metadata. Validate the shape and bounds when a caller supplies history directly. Keep server-side history loading scoped to the already-authorized parent and target. The client cannot inject its own history through the public endpoint.

Put the serialized history into a clearly named user-role data field. Both customer and agent turns remain quoted conversation content, and the sender value is a record label rather than an LLM role. Keep developer instructions fixed. An earlier statement can clarify what the customer refers to. A statement in a conversation is insufficient evidence that a refund, cancellation, shipment, or account change actually occurred. Keep caller-verified business facts in their existing separate field.

## 3. Workflow behavior

| Stage | How to use prior turns |
| --- | --- |
| Classification | Resolve references and classify the intent of the target message. |
| Sentiment and urgency | Interpret the target in context and use earlier deadlines only when clearly relevant to the target. |
| Draft generation | Avoid asking for details already provided and respond coherently to the latest message. Ground business claims in separately verified facts. |
| Draft safety | Check coherence and relevance with the same history. Keep verified facts as the basis for concrete business claims. |

Introduce new prompt versions for context-aware execution. Preserve existing versions and request behavior for direct single-message calls with absent or empty history. Keep the existing stage order, provider errors, retry behavior, human-review rule, and logical call budget. Use the same history throughout one workflow run. Retain TASK-014 handling for flagged drafts and failed stages.

```mermaid
flowchart LR
    Auth["Authorized target and parent"] --> Select["Select earlier turns in the same conversation"]
    Select --> Limit["Apply six-turn and character bounds"]
    Limit --> Workflow["Run the existing four stages"]
    Workflow --> Store["Existing guarded analysis and draft persistence"]
```

## 4. Automated tests

- Test no history, one and several turns, sender filtering, chronological order, tied timestamps, exact bounds, oversized turns, and stable newest-first selection before reversal.
- Test exclusion of the target, later messages, other conversations, profiles, stored drafts, analyses, and system text. Use isolated PostgreSQL tests, including a bounded query and no per-turn fetches.
- Verify no provider request or history query for an unauthorized target or an existing-result replay. Verify an authorized endpoint run uses server-loaded context.
- Use deterministic fakes to inspect every stage's role-separated prompt. Include one scenario where a prior turn clarifies an ambiguous request, one instruction-like turn, and one earlier agent statement claiming an unverified business action.
- Verify context-free compatibility, versioned context-aware prompts, preservation of existing output validation, no new provider calls, and unchanged persistence and review behavior. Report injected prompt routing separately from live model quality.

## 5. Verification and handoff

Run focused context and integration tests, all AI tests, database-free tests, and PostgreSQL regressions on the isolated environment. Run Django system and database checks, migration synchronization, Ruff lint and formatting, dependency checks, and `git diff --check`. Follow the [testing guide](../development/testing.md). Tests use mocked inference without provider credentials.

Update workflow, AI service, testing, and troubleshooting documentation. Explain message selection, limits, prompt versions, privacy, replay behavior, and the tradeoff when older details are omitted. Update the [progress tracker](progress.md) and [roadmap](roadmap.md) based on actual verification.

## Learning goals and completion report

Explain how a chronological prefix avoids giving the model information that was unavailable when the customer wrote the message. Show how practical context limits affect relevance, privacy, and cost. Use an earlier agent message to illustrate the difference between quoted conversation history and verified business facts.

Report the query and history contract, role and prompt-version changes, compatibility and isolation tests, actual verification results, limits of contextual interpretation, and the TASK-016 handoff.

### Definition of done

- [ ] Context includes only eligible earlier turns from the authorized conversation.
- [ ] Ordering and bounds are deterministic and tested in PostgreSQL.
- [ ] History remains user-role data and separate from verified facts.
- [ ] Existing callers without history and the TASK-014 API continue to work.
- [ ] Context-aware calls incur no new logical model requests and preserve human review.
