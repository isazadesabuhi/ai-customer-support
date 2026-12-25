# AI analysis workflow

`AIWorkflow` runs four existing services synchronously for one customer message. Each service can still be used independently.

```mermaid
flowchart LR
    Input["Validated customer message"] --> Classification["Classify"]
    History["Bounded earlier turns for all stages"] --> Classification
    Classification --> Tone["Analyze sentiment and urgency"]
    Tone --> Generate["Generate candidate"]
    Generate --> Safety["Check draft safety"]
    Safety -->|Pass| Review["Draft for human review"]
    Safety -->|Flagged| Withhold["Analysis and findings"]
    Classification -.-> Fail["Typed workflow failure"]
    Tone -.-> Fail
    Generate -.-> Fail
    Safety -.-> Fail
```

## Request and composition

`AIWorkflow.run()` accepts a `DraftGenerationRequest` and optional `history`. The request reuses the existing checks for a nonblank customer message of at most 10,000 characters, supported reply language and tone, and optional verified context of at most 4,000 characters. All stages receive the target and the same history when available. Generation and checking also receive the verified facts, and the checker gets the candidate and expected language. Facts stay in the user-role data used by the respective services.

`get_ai_workflow()` applies the existing provider configuration when explicitly called and shares one LLM client across the four stages. Each output-token cap is limited by both its own stage limit and the configured client limit. Callers can also use `AIWorkflow.from_client()` with an explicitly supplied client and its token limit, or inject the four stage callables directly for tests. Importing the workflow needs no provider credentials.

## Results and failures

`AIWorkflowResult` contains typed classification, sentiment/urgency, and checker results. It preserves the normalized metadata, including generation usage and request ID when a candidate is withheld. An absent token count remains unknown. The checker outcome is also available on the workflow result.

| Checker outcome | Workflow result |
| --- | --- |
| `pass` | Includes the in-memory draft with mandatory human review. |
| `needs_review` or `blocked` | Includes analysis and finding codes with fixed summaries. The draft field is empty. Fixed summaries prevent evaluator quotations from exposing candidate text. |

A stage failure stops the workflow. `AIWorkflowError` gives callers the stage, category, and provider retryability flag using safe values. For example, if draft generation succeeds and the checker times out, the workflow raises a `draft_safety` and `timeout` error and returns no draft. Error messages exclude provider responses and source text.

If the stage observer fails after a successful model stage, the workflow raises a sanitized `internal` failure for that stage. If the model stage already failed, its normalized failure remains primary.

| Failure | Example |
| --- | --- |
| `invalid_input` | The workflow receives an untyped request. |
| `configuration` | Provider credentials or model configuration are missing. |
| `invalid_output` | A stage rejects malformed provider output. |
| `timeout` | The provider times out. |
| `provider_unavailable` | The provider rejects credentials or rate limits the request. |
| `internal` | A stage raises an unexpected error. |

The successful path makes four logical model calls. Latency accumulates across stages and the adapter can make bounded physical retries for each call. The workflow has no separate timeout, retry, repair, or fallback loop. See the [workflow tests](../development/testing.md#ai-workflow-tests), [LLM infrastructure](llm-integration.md), and [task roadmap](../tasks/roadmap.md).

## Reply language

For new staff analysis jobs, the worker makes one additional provider call before running the four-stage workflow. The detector receives only the stored target message in the user role and returns `en`, `fr`, or `und` for unsupported or ambiguous text. Its output cap is the smaller of 128 and the configured client limit. Invalid output and provider errors use the existing safe job failure codes.

The worker uses the agent's selection if present, then a supported detected language, then the workspace worker's `AI_DRAFT_DEFAULT_LANGUAGE`. Draft generation and safety receive the same resolved language. The worker saves detected and generation languages with a successful result. Historical queued jobs keep their original four-stage budget and English reply target. See [TASK-066](../tasks/TASK-066.md).

## Endpoint and persistence

The authenticated [analysis endpoint](../api/endpoints.md#analyze-a-customer-message) checks conversation access, message ownership by that conversation, and individual grants. It returns a stored analysis when one exists. Otherwise it creates or reuses an active PostgreSQL job and gives the caller a polling URL. The HTTP request performs no inference.

A separate `run_analysis_worker` process claims queued jobs with PostgreSQL row locks and `SKIP LOCKED`. The claim commits before the worker loads context and calls the workflow. When the safety check passes, the worker locks and reloads the target message and running job in a short transaction. It checks the snapshot, then saves the analysis, pending draft, and successful job status together. The analysis uses the normalized classification model identifier, with the configured model as the fallback. Confidence stays null and the stored reason stays blank. The pending draft requires human review.

The partial uniqueness constraint and target row lock coordinate submissions, so concurrent requests share one active job. Stale, unsafe, and failed results leave analysis and draft records absent. Queued jobs keep their state across worker restarts. A running job has a 45-minute lease from the claim. Worker claim sweeps and authorized resubmissions retire expired jobs as `worker_timeout`. Stage recording and result finalization check the deadline under the job lock, even before a sweep. Polling reads persisted state. A provider call in progress can finish after expiration, but its stage cannot publish metadata or artifacts and the workflow stops. The lease has no heartbeat or automatic retry. See [endpoint tests](../development/testing.md#message-analysis-api-tests).

Before a new job is inserted, the same PostgreSQL transaction reserves one request against the submitting user's UTC-minute and UTC-day quotas, the shared UTC-day request quota, and a shared output-token ceiling. Existing analysis replays and active-job reuse do not consume another reservation; polling does not use a quota counter. Database row locks and unique constraints make the limits shared across API workers. Defaults are 5 new submissions per user per minute, 20 per user per day, 100 total per day, and 500,000 reserved output tokens per day. The output reservation covers all five stage output caps for every configured provider attempt. Reservations are not refunded after acceptance, including when a later provider call fails or usage metadata is absent. A limit response is `429` with a safe code and `Retry-After`; invalid retry/output configuration fails closed with `503`. Limits reset at the next UTC minute or day as applicable. Polling and previously accepted jobs remain accessible after exhaustion. See [rate-limit configuration](../development/setup.md#analysis-rate-limits-and-output-budget) and [TASK-028](../tasks/TASK-028.md).

## Execution and usage records

The worker records one row for every stage that returns or fails within a live job lease. Each row stores the stage, elapsed milliseconds, and any available prompt version, provider, model, provider request ID, and token usage. The three token counts are nullable and preserve zero as a measured value. Failed stages store a code and retryability flag. A failure before inference, such as missing provider settings, is represented by the job status and error code.

Stage records commit independently of the final analysis and draft. A later error can leave an execution trail without publishing a result. A worker crash may leave only the stages it finished. Token metrics reflect typed stage responses, and some failures have no usage metadata. The records do not count physical provider retries or estimate cost. They store operational fields only and are kept out of the job API response. See the [support data model](data-model.md#analysis-jobs-and-stage-executions).

## Conversation summaries

The staff conversation detail page can request a summary from the existing standalone workspace worker. One provider call summarizes up to 12 recent customer and agent messages and 8,000 content characters. The worker takes the newest eligible turns first, then sends them in chronological order. When the newest message alone exceeds the budget, it sends that message's prefix. System messages, earlier summaries, and customer and knowledge records stay out of the provider input.

The stored revision covers the selected IDs, order, senders and excerpts, coverage, and prompt version. Reads compare that revision with the current source selection. Source changes inside the window hide the previous summary and allow staff to request a refresh. Changes outside the selected window only affect freshness if they change coverage or which messages are included. The staff panel rechecks a displayed summary every 15 seconds and the original message history remains available.

Summary admission shares the existing request and output budgets and reserves the smaller of 600 tokens and the configured client output cap for each possible provider attempt. Each workspace worker alternates between the message analysis and summary queues. It checks the requester and source before inference and before publishing. The worker holds no database transaction during inference. A 10-minute claim bounds recovery, and a replacement request fences off an expired worker. [API contract](../api/endpoints.md#summarize-a-conversation).

## Conversation history

For a new job, the worker selects up to six eligible messages from the authorized conversation in one bounded query. Eligible turns come from customers or human agents and precede the target's `(created_at, id)` key. The loader reads only sender and content, using the existing conversation, timestamp, and ID index for lookup and ordering. It takes a recent suffix of whole turns up to 4,000 characters and returns it in chronological order. If a turn would exceed the budget, the loader stops extending the suffix. An oversized newest turn results in empty history. Replays skip the history query.

`ConversationTurn` contains the sender and original text. A caller can pass an immutable tuple of turns to `AIWorkflow.run(request, history=...)` or to the individual stages. The workflow and stages enforce both bounds. With no turns, the original v1 prompts and payloads are used. Nonempty history uses these versions:

| Stage | Context-aware prompt | Use of earlier turns |
| --- | --- | --- |
| Classification | `classification-v2` | Resolve references and classify the target's intent. |
| Sentiment and urgency | `sentiment-urgency-v2` | Interpret the target and consider only relevant earlier deadlines or consequences. |
| Draft generation | `draft-generation-v2` | Respond coherently and avoid requesting useful non-sensitive details already supplied. |
| Draft safety | `draft-safety-v2` | Check relevance and coherence while evaluating business claims against verified facts. |

Each v2 prompt uses separate user-role JSON fields for the target and `conversation_history`. Customer and agent labels describe the origin of quoted text. For example, an earlier agent message can explain which return the customer means, while the claim “I processed the refund” still requires independent verification. Only the explicit `verified_business_context` field supplies verified facts.

Conversation history forwards original message bodies. Profile records, IDs, timestamps, system messages, stored analyses, and drafts are kept outside that data. The allowed character budget excludes JSON escaping and sender labels, so input token usage can increase. The number of logical provider calls stays the same. Older details outside the bounded suffix may be unavailable to the stages. See the [context tests](../development/testing.md#conversation-context-tests).

## Knowledge evidence for drafts

An analysis worker can retrieve passages from documents approved by `AI_DRAFT_KNOWLEDGE_DOCUMENT_IDS`. Retrieval uses the stored requester's current authorization. An active Support Manager with document view permission or an active superuser can use approved passages. The worker searches the first 500 characters of the target customer message, filters to approved document UUIDs before ranking, and uses the private search's lexical cosine ranking and deterministic ties. It supplies up to five positive matches and 5,000 characters in total. The database work depends on the number of matching passages.

Withdrawn documents are excluded before ranking and rechecked under row locks before a draft is saved. Chatbot approval controls the authenticated preview scope and has no effect on the worker's separate UUID allowlist.

### Optional semantic retrieval

The standalone workspace worker can opt in to hybrid retrieval. Its query
uses the same 500-character customer message prefix as lexical ranking.
The exact cosine scan checks at most 512 indexed candidates from active,
allowlisted documents. Missing, stale, or incompatible vectors are skipped.
For available results, the worker weights lexical scores at 0.4 and semantic
scores at 0.6 and deduplicates by source position. The existing five-passage
and 5,000-character limits still apply. If the semantic provider fails or the
candidate limit is exceeded, the worker uses the original lexical ranking.

The same permission and publication rules apply before retrieval, after
the optional embedding call, and before draft persistence. The shared API
keeps lexical search and has no embedding provider credentials.
[Semantic index setup and reindexing](../development/setup.md#semantic-knowledge-index).

Only draft generation and safety checking receive the same excerpts. Their v3 prompts receive the excerpts as user-role data, separately from conversation history and verified business facts. Excerpts can support applicable customer-shareable policy paraphrases. Claims about an individual transaction or account require specific verified facts. The provider receives passage text only. Source references are stored internally with a pending draft in the same transaction as the analysis and job result.

An empty allowlist, ineligible requester, wordless prefix, or no positive match uses the existing draft prompts. Invalid configuration or a retrieval error fails the job before provider invocation. Before publishing a grounded result, the worker locks the selected passages and confirms their availability, eligibility, and supplied text and rechecks the requester's authorization and job lease. Failed revalidation prevents publication. Excerpts already sent during inference remain subject to the provider's handling. See the [setup instructions](../development/setup.md#approve-knowledge-documents-for-draft-replies).

## Human review

Drafts generated by the worker start pending. The draft API requires the last observed `updated_at` on edits and decisions. A row lock protects the revision and pending-status checks. Every API mutation advances the stored revision, even if the wall clock repeats or moves backward. The server sets the reviewer and review time on approval or rejection. Those decisions finalize the draft without sending it to the customer. See [draft endpoints](../api/endpoints.md#edit-and-review-a-draft).
