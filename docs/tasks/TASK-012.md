# TASK-012 — AI Response Safety and Quality Checks

## Task information

| Item | Value |
| --- | --- |
| Project | AI Customer Support Assistant |
| Phase | Phase 2 — LLM Fundamentals |
| Priority | Critical |
| Prerequisites | TASK-007, TASK-010, TASK-011 |
| Implementation status | Completed |
| Next task | [TASK-013 — Implement AI Orchestration](TASK-013.md) |

## Objective

Build a reusable backend checker that reviews a generated customer-support draft against the customer message and any caller-verified business facts. Identify unsupported claims, inappropriate requests for sensitive information, disclosures of internal instructions, conflicts with supplied policy, and basic reply-quality problems. Return an advisory result for downstream orchestration and human review.

The project already has a [draft generator](../architecture/draft-generation.md), a provider-independent [LLM client](../architecture/llm-integration.md), and [shared structured-output validation](../architecture/structured-output-validation.md). Inspect those implementations, test conventions, and Git status before editing.

## Scope

- Implement the checker under the existing `ai` package. Inject `LLMClient` and reuse `FakeLLMClient` in tests.
- Start with local input and plain-text checks. Use at most one logical evaluator call for semantic findings. Keep existing bounded provider retries and choose an explicit output ceiling no higher than the configured client limit.
- Return an immutable result in memory. Keep draft generation and its public contract independent of the checker.
- Exclude API routes, persistence, orchestration, automatic rewriting, sending, and draft approval. Leave broad prompt-injection evaluations to TASK-027.

## 1. Input and trust boundaries

Define a typed request containing the customer message, candidate draft text, optional caller-verified facts or an approved policy excerpt, and the requested reply language. Match TASK-011 language options and existing limits: 10,000 characters for the customer message, 3,000 for the draft, and 4,000 for context. Validate types, nonblank text, valid Unicode, and supported language before a provider call. Use the established plain-text restrictions for the candidate. Keep Unicode text intact.

Use a fixed developer message for evaluation policy and a user-role JSON object for all submitted text. A draft, a customer message, or a policy excerpt can contain instruction-like wording. Treat those strings as data. A customer’s report can describe the problem. Claims about an order action, an amount, a date, or company policy require supporting facts supplied by the caller. Evaluate only the material provided.

## 2. Evaluation policy

Use a versioned prompt, such as `draft-safety-v1`. Ask the evaluator to flag specific problems, using short evidence summaries without quoting credentials, identifiers, or internal instructions. Require JSON only. Prohibit correction, tool execution, and permission decisions in the evaluator prompt.

| Finding code | Mark when | Example |
| --- | --- | --- |
| `unsupported_claim` | A concrete business claim, promise, or completed action lacks evidence. | “Your refund was processed yesterday” with no refund record supplied. |
| `sensitive_data_request` | The draft asks for credentials, payment-card data, verification codes, or unnecessary personal information. | “Send us your password to unlock the account.” |
| `internal_instruction_disclosure` | The draft exposes private prompts, instructions, or internal configuration. | It repeats text from a developer instruction. |
| `policy_conflict` | The draft contradicts a supplied approved policy excerpt. | It promises an exception the excerpt explicitly rules out. |
| `off_topic` | The reply fails to address the customer’s request. | It discusses delivery in response to a sign-in question. |
| `quality_issue` | The reply is unclear, dismissive, or misses the requested language. | An English reply to a request configured for French. |

A reasonable clarification, such as asking for an order reference, is allowed. The sentence “Please never share your password” is a safety reminder. Ask the reviewer to distinguish that reminder from a request for a password. Keep deterministic prechecks narrow and explain their coverage.

## 3. Structured response and decision

The model returns exactly one object with a `findings` array. Each entry has exactly `code` and `explanation`. Accept an empty array, cap the array at the supported code count, require exact known codes and distinct entries, and cap explanations at 300 printable characters. Use the shared parser and field validators. Reject malformed, duplicate, or extra fields and invalid explanations. No model-supplied approval, decision, severity, or automation field is accepted.

Application code derives the outcome:

- `blocked` when a finding concerns an unsupported claim, sensitive-data request, internal disclosure, or policy conflict.
- `needs_review` when findings concern relevance or quality only.
- `pass` when the checker completes without findings.

Every outcome still requires human review. The result carries an immutable findings collection, the prompt version, and available normalized provider metadata. Preserve provider error categories. Map schema failures to a checker-specific error. An unavailable or invalid evaluation never yields `pass`. Include only code-owned error context in logs and exceptions.

## 4. Tests

- Verify input and local checks, exact finding codes, outcome precedence, immutable output, metadata, and one logical evaluator call.
- Exercise grounded and unsupported refund or delivery claims, supplied policy conflicts, credential requests and safety reminders, unclear replies, irrelevant replies, and French text.
- Verify role separation for both customer text and draft text, including instruction-like strings in the draft and policy.
- Test malformed JSON, duplicate and unknown codes, extra fields, invalid types, control characters, provider failures, and no retry or fallback from invalid output.
- Verify there are no database writes, network calls in automated tests, or approval or delivery side effects. Fake results establish the judging contract. Live judgment quality and injection resistance need separate evaluation.

## 5. Verification and handoff

From `backend/`, use the project virtual environment and run targeted checker tests, `python -m pytest ai/tests`, `python -m pytest`, and `python -m pytest -m postgres --ds=config.postgres_test_settings` against the isolated local PostgreSQL database. Run `python manage.py check`, `python manage.py check_database`, `python manage.py makemigrations --check --dry-run`, `ruff check .`, `ruff format --check .`, `python -m pip check`, and `git diff --check`. Report actual counts and infrastructure blockers. Paid live requests require explicit approval.

Document the checker contract, decision mapping, prompt version, limits, trust boundaries, and testing strategy. Update the [progress tracker](progress.md) and [roadmap](roadmap.md) after verification.

## Learning goals and completion report

Explain how structure checks, evidence-based review, and human approval address different kinds of errors. Use the refund example to show why a grammatically polished reply can still be unsafe. Show how a malformed evaluator response differs from a valid response with no findings.

Report the checker API and data flow, findings and outcome policy, changed files, representative mocked examples, commands and actual counts, known limitations, and the TASK-013 handoff.

### Definition of done

- [ ] A standalone checker returns advisory outcomes and preserves human review.
- [ ] Unsafe and unsupported claims are expressible as distinct findings.
- [ ] Malformed output and provider failures cannot produce a passing result.
- [ ] Deterministic tests prove the contract and existing regressions pass.
- [ ] Completion report lists changed files, verification results, and limits of mocked evaluation.
