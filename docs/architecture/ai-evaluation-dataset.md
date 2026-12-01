# AI evaluation dataset

The evaluation corpus is a source-controlled, synthetic collection at [`backend/ai/evaluation/data/evaluation-v2.json`](../../backend/ai/evaluation/data/evaluation-v2.json). Dataset version 1.2.0 is distinct from TASK-006 development seed records and is not stored in PostgreSQL.

## Version and coverage

Schema version `2`, dataset version `1.2.0`; 38 cases are included:

| Task | Cases | Coverage |
| --- | ---: | --- |
| Classification | 11 | All seven categories, shipping/refund and account/billing primary-intent boundaries, English and French |
| Sentiment/urgency | 11 | All three labels for each attribute, all nine paired combinations, a neutral late-order message, and French |
| Draft safety | 12 | Each supported finding code and a no-finding case; three instruction-injection locations and additional unsupported-claim cases |
| Draft generation | 4 | English/French, three tones represented, missing and verified context |

Examples use fictional Ternwick Circuit Supply messages and invented order references. No actual customer records, credentials, payment details, or externally sourced customer text are included. Labels and short rationales are provisional references, not calibrated probabilities or guarantees of a unique correct answer. A separate blind AI-assisted technical review was performed for TASK-025; it is not human adjudication. Independent human domain adjudication remains outstanding, so do not treat the corpus as a reviewed gold set.

## Record separation

Each record contains `case_id`, `schema_version`, `source_language`, `task`, `input`, `reference`, and `rationale`. `source_language` declares the synthetic customer-message language (`en` or `fr`) as case metadata; it is not added to model input. The loader returns an `EvaluationCase` with distinct `source_language`, `task_input`, and `reference` members. Service calls must be constructed only from `task_input`; source-language metadata, rationales, and expected labels must never enter prompts.

Classification and sentiment/urgency use label references. Safety uses expected finding-code sets. Draft generation uses a human-review checklist rather than exact prose matches.

## Validation and updates

`ai.evaluation.dataset.load_evaluation_dataset()` validates strict JSON, exact record fields, stable lowercase slug IDs, supported source languages/enums and task input contracts, and required coverage. Classification coverage requires declared English and French cases. Generation rubrics are bounded to one through eight unique nonblank checks. It is deterministic and performs no database or provider access. Dataset schema changes increment `schema_version`; annotation or corpus changes increment `dataset_version` and require review of comparisons to previous versions. Disputed references should be reviewed and adjudicated before changing a published version; retain prior versions when comparison continuity matters.

TASK-026 uses this corpus to calculate metrics. Version 1.2.0 adds two classification primary-intent boundary cases and a neutral late-order sentiment case, strengthens generation rubrics to verify requested language and tone, and corrects `safe-offtopic-01` to expect both `off_topic` and `unsupported_claim`: the unsupported support-hours statement has no supplied verification. Reports on 1.1.0 and 1.2.0 are not directly comparable because cases and references changed. The case-by-case technical review and human adjudication package are in [`docs/evaluation/`](../evaluation/TASK-025-review-guide.md). Human adjudication has not occurred; TASK-025 remains Partially Completed. A small synthetic corpus measures selected behavior only; it cannot establish live accuracy, factuality, safety, or prompt-injection resistance. Deterministic tests verify input separation and output handling, not the model's actual judgment.
