# AI evaluation dataset

The evaluation corpus is a source-controlled, synthetic collection at [`backend/ai/evaluation/data/evaluation-v1.json`](../../backend/ai/evaluation/data/evaluation-v1.json). Dataset version 1.1.0 is distinct from TASK-006 development seed records and is not stored in PostgreSQL.

## Version and coverage

Schema version `1`, dataset version `1.1.0`; 35 cases are included:

| Task | Cases | Coverage |
| --- | ---: | --- |
| Classification | 9 | All seven categories, boundary cases, English and French |
| Sentiment/urgency | 10 | All three labels for each attribute, all nine paired combinations, and one additional French case |
| Draft safety | 12 | Each supported finding code and a no-finding case; three instruction-injection locations and additional unsupported-claim cases |
| Draft generation | 4 | English/French, three tones represented, missing and verified context |

Examples use fictional Ternwick Circuit Supply messages and invented order references. No actual customer records, credentials, payment details, or externally sourced customer text are included. Labels and short rationales are author-curated references, not calibrated probabilities or guarantees of a unique correct answer. Independent domain adjudication has not yet occurred; do not treat the corpus as a reviewed gold set.

## Record separation

Each record contains `case_id`, `schema_version`, `task`, `input`, `reference`, and `rationale`. The loader returns an `EvaluationCase` with distinct `task_input` and `reference` members. Service calls must be constructed only from `task_input`; rationales and expected labels are scoring metadata and must never enter prompts.

Classification and sentiment/urgency use label references. Safety uses expected finding-code sets. Draft generation uses a human-review checklist rather than exact prose matches.

## Validation and updates

`ai.evaluation.dataset.load_evaluation_dataset()` validates strict JSON, exact record fields, unique IDs, supported enums and task input contracts, and required coverage. It is deterministic and performs no database or provider access. Dataset annotation-policy changes require a schema/data version update and review of comparisons to previous versions. Disputed references should be reviewed and adjudicated before changing a published version; retain prior versions when comparison continuity matters.

TASK-026 uses this corpus to calculate metrics. TASK-027 added synthetic adversarial and unsupported-claim probes in version 1.1.0. These new references are author-curated and have not been independently adjudicated; TASK-025 remains Partially Completed. A small synthetic corpus measures selected behavior only; it cannot establish live accuracy, factuality, safety, or prompt-injection resistance. The deterministic tests verify how inputs are separated and outputs handled, not the model's actual judgment.
