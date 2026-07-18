"""Annotation agreement metrics (engineering tools only; no fabricated IAA)."""

from __future__ import annotations

from collections import Counter
from typing import Any


def cohens_kappa(labels_a: list[Any], labels_b: list[Any]) -> float | None:
    if len(labels_a) != len(labels_b) or not labels_a:
        return None
    categories = sorted(set(labels_a) | set(labels_b), key=str)
    n = len(labels_a)
    matrix: dict[tuple[Any, Any], int] = Counter(zip(labels_a, labels_b))
    po = sum(matrix[(c, c)] for c in categories) / n
    pa = sum(matrix[(a, b)] for b in categories for a in categories if a == b) / n
    # simplify: use observed agreement minus chance
    count_a = Counter(labels_a)
    count_b = Counter(labels_b)
    pe = sum((count_a[c] / n) * (count_b[c] / n) for c in categories)
    if pe == 1.0:
        return 1.0 if po == 1.0 else 0.0
    return (po - pe) / (1 - pe)


def exact_match_rate(labels_a: list[Any], labels_b: list[Any]) -> float | None:
    if len(labels_a) != len(labels_b) or not labels_a:
        return None
    matches = sum(1 for a, b in zip(labels_a, labels_b) if a == b)
    return matches / len(labels_a)


def jaccard_sets(a: set[Any], b: set[Any]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    return len(a & b) / len(union) if union else 0.0


def compute_agreement(
    annotations_by_annotator: dict[str, list[dict[str, Any]]],
    *,
    label_key: str = "risk_level",
) -> dict[str, Any]:
    annotators = list(annotations_by_annotator)
    if len(annotators) < 2:
        return {
            "agreement_available": False,
            "reason": "insufficient_independent_annotators",
        }
    a_id, b_id = annotators[0], annotators[1]
    a_rows = {row["case_id"]: row for row in annotations_by_annotator[a_id]}
    b_rows = {row["case_id"]: row for row in annotations_by_annotator[b_id]}
    shared = sorted(set(a_rows) & set(b_rows))
    labels_a = [a_rows[cid].get("labels", {}).get(label_key) for cid in shared]
    labels_b = [b_rows[cid].get("labels", {}).get(label_key) for cid in shared]
    return {
        "agreement_available": True,
        "annotator_pair": [a_id, b_id],
        "shared_case_count": len(shared),
        "exact_match": exact_match_rate(labels_a, labels_b),
        "cohens_kappa": cohens_kappa(labels_a, labels_b),
        "label_key": label_key,
    }


def fleiss_kappa(ratings: list[list[Any]]) -> float | None:
    """Fleiss' kappa for equally sized independent rating rows."""
    if not ratings or len({len(row) for row in ratings}) != 1 or len(ratings[0]) < 2:
        return None
    categories = sorted({label for row in ratings for label in row}, key=str)
    n, raters = len(ratings), len(ratings[0])
    row_agreement = []
    totals = Counter()
    for row in ratings:
        counts = Counter(row)
        totals.update(row)
        row_agreement.append(sum(count * count for count in counts.values()) - raters)
    observed = sum(value / (raters * (raters - 1)) for value in row_agreement) / n
    expected = sum((totals[category] / (n * raters)) ** 2 for category in categories)
    return None if expected == 1 else (observed - expected) / (1 - expected)


def krippendorff_alpha_nominal(ratings: list[list[Any | None]]) -> float | None:
    """Nominal alpha with missing ratings excluded pairwise."""
    pairs, disagreements = 0, 0
    counts = Counter(label for row in ratings for label in row if label is not None)
    for row in ratings:
        present = [label for label in row if label is not None]
        for index, left in enumerate(present):
            for right in present[index + 1 :]:
                pairs += 1
                disagreements += left != right
    total = sum(counts.values())
    if pairs == 0 or total < 2:
        return None
    observed = disagreements / pairs
    expected = 1 - sum((count / total) ** 2 for count in counts.values())
    return 1.0 if expected == 0 and observed == 0 else (None if expected == 0 else 1 - observed / expected)
