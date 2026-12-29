# TASK-036 — Knowledge-base vector search

Phase 7. Status: Completed. Depends on the [document ingestion API](TASK-035.md) and PostgreSQL.

## Contract and acceptance criteria

Managers with document view permission and superusers can search private document passages through a session- and CSRF-protected JSON POST. A query contains 1–500 characters and at least one word. Return up to five positive cosine similarities, highest first, with deterministic ties, source UUID, filename, passage number and text. Empty matches return an empty list.

Use local sparse term-frequency vectors for exact lexical similarity. Preserve source text in contiguous passages of at most 1,000 characters. Index existing documents on migration and new uploads atomically. Duplicate uploads reuse the original index. Search and indexing require no external provider. Answer generation belongs to TASK-037.

## Verification

Test ranking, ties, empty matches, passage boundaries, indexing and replay, authorization, CSRF, and invalid input. Verify the migration on PostgreSQL, run the backend regressions, lint, formatting and migration checks, then review and run hosted CI before merging.
