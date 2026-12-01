# Automated AI evaluation

TASK-026 adds the `python manage.py evaluate_ai` command. It consumes the versioned [synthetic dataset](ai-evaluation-dataset.md) through existing provider-independent AI services and reports reproducible metrics. It does not write support data or usage records.

## Safe execution modes

Default mode loads and validates the local dataset, reports task coverage and whether the environment appears configured, and sends no provider request. It does not construct the LLM client. Live mode requires both explicit `--live` and a positive `--limit` no greater than 50. An optional `--task` restricts the selection. The command prints the logical request budget before client creation. One selected case equals one logical service request; the existing SDK may make bounded retries, which can incur additional costs.

```powershell
python manage.py evaluate_ai
python manage.py evaluate_ai --live --limit 10 --task classification
```

No actual live evaluation was run when implementing this command. Tests use deterministic fake clients.

## Metrics

- Classification reports sample count, correct count, failures, exact accuracy, confusion matrix, and per-category precision, recall, F1, and macro-F1.
- Sentiment and urgency are scored separately with per-label metrics and exact accuracy, plus joint-pair accuracy.
- Draft safety compares expected and observed finding-code sets, reports exact-set accuracy and per-code precision/recall/F1. Invalid output is a failed case and cannot pass an empty expected set.
- Draft generation reports valid structured-output rate and failures. It does not automatically score semantic quality, factual accuracy, or rubric text.

Precision/recall/F1 use zero when their denominator is zero; empty exact-accuracy denominators are represented as `null`. Failed cases remain in denominators and appear individually with sanitized error categories. Usage token fields include reported totals and unknown counts. Monetary cost is not estimated.

## Report and limits

The JSON report contains schema and dataset versions, run ID and timestamps, provider/model, selected prompt versions and task counts, logical request budget, completed/failed/skipped/incomplete counts, metrics, usage coverage, and per-case labels/status. It excludes input messages, references, rationales, prompts, generated drafts, credentials, and raw exception messages. The selected case limit bounds report size. The current synchronous runner emits zero skipped or incomplete cases; an interrupted run raises before a complete report is printed.

A synthetic benchmark can detect regressions on its cases but cannot establish real-world accuracy, factual correctness, safety, accessibility, or resistance to prompt injection. The TASK-025 references, including the TASK-027 adversarial additions in 1.1.0 and the audited boundary cases/correction in 1.2.0, remain provisional pending human domain adjudication; treat reported quality scores as provisional. The update changed the case set and one safety reference, so reports across dataset versions are not directly comparable. Generation rubrics require human review. See [TASK-027](../tasks/TASK-027.md) for attack coverage and interpretation limits; cost controls are TASK-028.
