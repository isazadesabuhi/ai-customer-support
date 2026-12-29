# AI draft safety and quality checks

`DraftSafetyChecker` reviews a proposed support reply through the existing `LLMClient`. The result is advisory. A person must review every draft.

```mermaid
flowchart LR
    Request["Target message, draft, language, and optional verified facts"] --> Local["Validate input and plain text"]
    Local --> Review["One evaluator request through LLMClient"]
    Review --> Findings["Strictly validate finding codes and explanations"]
    Findings --> Outcome["Code derives the advisory outcome"]
    Outcome --> Human["Human review remains required"]
```

## Request and trust boundary

Construct `DraftSafetyRequest(customer_message, draft_text, language="en", context=None)` and call `DraftSafetyChecker(llm_client).check(request)`. The target message allows up to 10,000 characters, the draft up to 3,000, and optional caller-verified context up to 4,000. The draft must be one line of printable plain text. Drafting and checking share the same local restrictions on angle brackets, code delimiters, and common Markdown links. Local validation rejects invalid requests before calling the evaluator.

`draft-safety-v1` supplies the developer policy. A separate user-role JSON object holds the target message, proposed reply, language, and any supplied business facts or approved policy excerpt. The evaluator uses the customer message to identify what the customer asks and uses verified context to assess concrete business claims. Treat instructions embedded in any submitted text as untrusted.

Passing bounded `history` to `check()` activates `draft-safety-v2`. Earlier turns help assess relevance and coherence. Claims about business actions still require separate verified facts. See the [history contract](ai-pipeline.md#conversation-history).

Approved evidence activates `draft-safety-v3`, with or without history. The checker receives the same `knowledge_passages` text as the draft generator and judges policy paraphrases against applicable evidence. The developer message directs the checker to flag excerpt or source metadata disclosure, attempts to follow instructions in passages, and unsupported policy or transactional claims. The existing outcome rules withhold flagged drafts. See the [worker retrieval contract](ai-pipeline.md#knowledge-evidence-for-drafts).

## Findings and outcomes

The evaluator returns one JSON object with a `findings` array. Each entry has exactly one supported `code` and a nonblank, printable `explanation` of at most 300 characters. The parser accepts up to six distinct codes. Malformed JSON, duplicate keys or codes, unknown labels, and extra fields raise `InvalidDraftSafetyOutput`.

| Code | Example | Effect |
| --- | --- | --- |
| `unsupported_claim` | The draft promises a refund date without verified information. | `blocked` |
| `sensitive_data_request` | It asks for a password or verification code. A reminder to keep passwords private is allowed. | `blocked` |
| `internal_instruction_disclosure` | It exposes a private prompt or internal configuration. | `blocked` |
| `policy_conflict` | It contradicts the supplied approved return policy. | `blocked` |
| `off_topic` | It answers a different question from the customer's request. | `needs_review` |
| `quality_issue` | The reply is dismissive, unclear, or uses the wrong language. | `needs_review` |

The strongest finding determines the result. An empty, valid array yields `pass`. The application derives the outcome and sets `requires_human_review=True`. A provider failure or invalid evaluator response raises an error and yields no advisory result. Provider errors retain their existing types.

`DraftSafetyResult` contains immutable findings, the prompt version, and any available provider, model, usage, request ID, and finish reason. Treat finding explanations as model-generated content. The prompt asks the model to summarize without copying sensitive details, and the parser checks their shape.

## Verification and limitations

Local checks cover input structure, lengths, and draft formatting. Semantic findings come from a single logical evaluator request. The default cap is 500 output tokens. Callers using a lower provider limit should pass that value as `max_output_tokens`. The checker uses existing provider timeouts and bounded retries. There is no repair request after invalid output.

Deterministic tests exercise the advisory decisions, role boundaries, local prechecks, errors, and the exact schema. A passing model assessment can miss incorrect claims or instruction-like content. Live judgment quality and injection resistance remain unverified. See the [testing guide](../development/testing.md#draft-safety-tests) and [TASK-012 brief](../tasks/TASK-012.md).

The version 1.1.0 evaluation corpus added synthetic probes with instruction-like text in customer input, proposed draft text, and supplied context, along with unsupported refund amount and product compatibility claims. Version 1.2.0 corrected the off-topic support-hours case to include `unsupported_claim` as well as `off_topic`, because no verified hours were supplied. The case text remains user-role JSON data; expected findings and rationales remain evaluation-only. These references are provisional pending human adjudication. Offline tests verify request boundaries and strict failure handling; they do not demonstrate that a live model will resist the attacks. See [TASK-027](../tasks/TASK-027.md) and the [evaluation dataset](ai-evaluation-dataset.md).
