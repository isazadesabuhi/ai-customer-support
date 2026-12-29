# TASK-071 — Semantic knowledge retrieval

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Status | Completed |
| Dependencies | Completed TASK-036 through TASK-037, TASK-040, and TASK-069 through TASK-070 |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [AI pipeline](../architecture/ai-pipeline.md), [Lexical search](TASK-036.md) |

## Objective

Improve knowledge retrieval for staff-reviewed drafts when customer wording differs from an approved source. Preserve existing lexical search and the established tenant, publication and authorization boundaries.

## Requirements

| ID | Behavior |
| --- | --- |
| FR-01 | Store versioned semantic vectors for passages indexed through an explicit standalone workspace command. Index only active documents listed in the existing worker allowlist. Preserve passage text and lexical vectors. |
| FR-02 | When the workspace worker opts in, use hybrid retrieval for eligible drafts. Blend lexical and semantic cosine scores, return at most five bounded passages, and retain original source references. With the feature off or a semantic provider failure, use the existing lexical ranking. |
| FR-03 | Apply workspace, authorization, withdrawal and existing document allowlist checks before calculating evidence. Skip missing, invalid, stale or incompatible embeddings. Keep chatbot-approved lexical preview scoped to approved sources. |
| FR-04 | Show semantic index coverage in the staff knowledge manager. Make reindexing explicit, resumable and idempotent by recording the model version and exact passage text digest. Existing stored vectors survive a failed rebuild batch. |
| FR-05 | Bound embeddings to 256 finite dimensions, request batches to 16 passages, and exact ranking to at most 512 eligible candidates. Fall back to lexical retrieval when that cap would be exceeded. Use the existing provider SDK through a provider-neutral interface. |

## Technical and failure behavior

- The default is off. Indexing uses `index_knowledge_embeddings --document ID --live`; use `--rebuild` for a new index run. The standalone worker flag `AI_DRAFT_SEMANTIC_SEARCH=true` permits at most one extra embedding request per eligible draft. The provider has no automatic retries for embedding calls. The shared API stores no provider credentials and makes no embedding requests.
- Use the existing provider configuration and the `text-embedding-3-small` adapter with a versioned 256-dimensional index. A native PostgreSQL array and bounded exact scan fit current workspace sizes without a new extension. No embedding vectors or provider responses are returned by private APIs.
- Recheck document eligibility and unchanged passage text before storing each batch. Lexical indexing of new uploads remains atomic. Semantic indexing is a separate operator action. Unchanged vectors can be reused after a transient failure.
- A query embedding contains only the bounded customer message. Index input consists only of allowlisted passage text. Enabling this feature may add provider costs. No paid calls are required to implement or verify the task.
- Anonymous semantic search, automatic reindex schedules, and production retrieval quality certification are outside scope.

## Verification

- [x] Deterministic fake embeddings retrieve authorized passages for synthetic paraphrases that lexical search misses. Tests cover provider failure, malformed vectors, stale or missing embeddings, withdrawal, version and candidate bounds, and tenant isolation.
- [x] Tests verify explicit indexing, idempotency, batch rollback and safe rebuilds. Mock provider transport verifies request shape and response ordering.
- [x] Existing APIs, worker regressions, frontend index coverage, migrations and production build passed local verification. See the [verification record](progress.md#task-071--semantic-knowledge-retrieval) for scope and limits.
