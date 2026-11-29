"""Small deterministic classification and multi-label evaluation metrics."""

from collections.abc import Iterable


def label_metrics(
    expected: Iterable[str], observed: Iterable[str], labels: Iterable[str]
) -> dict:
    expected_values = list(expected)
    observed_values = list(observed)
    label_values = tuple(labels)
    per_label = {}
    for label in label_values:
        true_positive = sum(
            gold == label and predicted == label
            for gold, predicted in zip(expected_values, observed_values)
        )
        false_positive = sum(
            gold != label and predicted == label
            for gold, predicted in zip(expected_values, observed_values)
        )
        false_negative = sum(
            gold == label and predicted != label
            for gold, predicted in zip(expected_values, observed_values)
        )
        precision = (
            true_positive / (true_positive + false_positive)
            if true_positive + false_positive
            else 0.0
        )
        recall = (
            true_positive / (true_positive + false_negative)
            if true_positive + false_negative
            else 0.0
        )
        f1 = (
            2 * precision * recall / (precision + recall) if precision + recall else 0.0
        )
        per_label[label] = {
            "true_positive": true_positive,
            "false_positive": false_positive,
            "false_negative": false_negative,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
    macro_f1 = (
        sum(item["f1"] for item in per_label.values()) / len(per_label)
        if per_label
        else None
    )
    return {"per_label": per_label, "macro_f1": macro_f1}


def classification_metrics(
    rows: list[tuple[str, str | None]], labels: Iterable[str]
) -> dict:
    label_values = tuple(labels)
    columns = (*label_values, "<failed>")
    matrix = {label: {column: 0 for column in columns} for label in label_values}
    for expected, observed in rows:
        matrix[expected][observed if observed in label_values else "<failed>"] += 1
    scored = label_metrics(
        (gold for gold, _ in rows), (predicted for _, predicted in rows), label_values
    )
    exact = sum(gold == predicted for gold, predicted in rows)
    return {
        "sample_count": len(rows),
        "correct": exact,
        "failed": sum(value is None for _, value in rows),
        "exact_accuracy": exact / len(rows) if rows else None,
        "confusion_matrix": matrix,
        **scored,
    }


def multilabel_metrics(
    rows: list[tuple[set[str], set[str] | None]], labels: Iterable[str]
) -> dict:
    label_values = tuple(labels)
    per_label = {}
    for label in label_values:
        tp = sum(
            predicted is not None and label in gold and label in predicted
            for gold, predicted in rows
        )
        fp = sum(
            predicted is not None and label not in gold and label in predicted
            for gold, predicted in rows
        )
        fn = sum(
            label in gold and (predicted is None or label not in predicted)
            for gold, predicted in rows
        )
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = (
            2 * precision * recall / (precision + recall) if precision + recall else 0.0
        )
        per_label[label] = {
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "precision": precision,
            "recall": recall,
            "f1": f1,
        }
    exact = sum(predicted is not None and gold == predicted for gold, predicted in rows)
    return {
        "sample_count": len(rows),
        "exact_set_correct": exact,
        "exact_set_accuracy": exact / len(rows) if rows else None,
        "failed": sum(predicted is None for _, predicted in rows),
        "per_code": per_label,
    }
