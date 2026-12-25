# TASK-070 — PDF and DOCX knowledge ingestion

## Overview

| Item | Value |
| --- | --- |
| Phase | Phase 7 — Advanced Features |
| Status | Completed |
| Dependencies | Completed TASK-035 through TASK-037, TASK-040, and TASK-069 |
| Related documents | [Commercial delivery plan](commercial-delivery-plan.md), [Knowledge management](TASK-069.md), [API reference](../api/endpoints.md) |

## Objective

Let authorized staff upload text-based PDF and DOCX files through the knowledge workspace and retrieve indexed passages with page or section references.

## Requirements

| ID | Behavior |
| --- | --- |
| FR-01 | Accept `.pdf` and `.docx` by the existing authenticated raw upload contract. Preserve text and Markdown input and the original upload response shape. Validate the declared format against file contents. |
| FR-02 | Bound binary input to 1 MiB, extracted text to 256 Ki characters, and the number of source pages or sections to 50. Bound DOCX member and expanded-byte counts and PDF stream decoding. Run binary extraction in a subprocess with an explicit 10-second limit. |
| FR-03 | Return actionable safe failures for encrypted, unreadable, unsupported, scanned-only, oversized and resource-limited files. Do not fetch external resources, execute embedded content, or publish a partial index. |
| FR-04 | Store the source format and byte size in management metadata and a source page or section on each extracted passage. Preserve zero-based passage positions and keep existing retrieval consumers compatible. The same binary filename and bytes replay the same record. |
| FR-05 | Show supported formats, successful indexing and provenance in the existing management UI. A rejected file surfaces its error and the operator can retry. |

## Technical and failure behavior

- Keep the 256 KiB raw limit for text and Markdown. Binary extraction completes before database writes start and preserves the existing atomic document and passage transaction. Uploaded raw files are not retained.
- Use a pinned PDF parser for embedded text. Parse DOCX package XML with bounded ZIP and XML handling. Reject macros, encrypted entries, invalid package metadata, and DTDs. OCR, Office execution, image ingestion and arbitrary archive input are outside scope.
- Use short synchronous admission with an isolated, time-limited parser process. Return `400` for invalid or unreadable sources and `413` for explicit size and expansion limits. Extraction timeouts give an actionable client error and leave no stored document.
- Management responses add source format, optional byte size for older records, and nullable passage source information. Keep authorization, CSRF, tenant isolation, and publication unchanged.

## Verification

- [x] Tests cover real PDF and DOCX extraction and search, page and section provenance, idempotency, invalid input, archive and parser limits, failure atomicity, and upload compatibility.
- [x] Frontend tests and Chrome verification cover binary upload feedback and source locations. Backend and frontend verification passed. See the [verification record](progress.md#task-070--pdf-and-docx-knowledge-ingestion).
