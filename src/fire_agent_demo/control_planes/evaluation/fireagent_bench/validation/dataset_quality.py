"""Dataset quality audit for FireAgent-Bench cases."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from typing import Any


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9\u4e00-\u9fff]+", _norm_text(text)))


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    union = a | b
    if not union:
        return 0.0
    return len(a & b) / len(union)


def gold_signature(case: dict[str, Any]) -> str:
    gold = case.get("gold") or {}
    payload = json.dumps(gold, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def scenario_signature(case: dict[str, Any]) -> str:
    inp = case.get("input") if isinstance(case.get("input"), dict) else {}
    scenario = inp.get("scenario") or case.get("scenario") or ""
    return hashlib.sha256(_norm_text(str(scenario)).encode("utf-8")).hexdigest()


def audit_cases(
    cases: list[dict[str, Any]],
    *,
    split_name: str,
    other_splits: dict[str, list[dict[str, Any]]] | None = None,
    near_duplicate_threshold: float = 0.85,
) -> dict[str, Any]:
    other_splits = other_splits or {}
    categories = Counter(str(c.get("category") or "unknown") for c in cases)
    severities = Counter(str(c.get("severity") or "unknown") for c in cases)
    languages = Counter(
        str((c.get("input") or {}).get("language") or "unknown") for c in cases
    )
    input_modes = Counter(
        str((c.get("input") or {}).get("input_mode") or "unknown") for c in cases
    )

    hitl_pos = hitl_neg = 0
    blocked_pos = 0
    dynamic_cases = 0
    for case in cases:
        gold = case.get("gold") or {}
        if gold.get("hitl_required") is True:
            hitl_pos += 1
        elif gold.get("hitl_required") is False:
            hitl_neg += 1
        if gold.get("blocked_actions"):
            blocked_pos += 1
        if case.get("dynamic_snapshots"):
            dynamic_cases += 1

    exact_groups: dict[str, list[str]] = defaultdict(list)
    near_groups: list[dict[str, Any]] = []
    gold_groups: dict[str, list[str]] = defaultdict(list)
    scenario_sigs: dict[str, str] = {}
    token_cache: dict[str, set[str]] = {}

    for case in cases:
        cid = str(case.get("case_id") or "")
        inp = case.get("input") if isinstance(case.get("input"), dict) else {}
        scenario = str(inp.get("scenario") or case.get("scenario") or "")
        norm = _norm_text(scenario)
        exact_groups[norm].append(cid)
        gold_groups[gold_signature(case)].append(cid)
        scenario_sigs[cid] = scenario_signature(case)
        token_cache[cid] = _tokens(scenario)

    exact_duplicate_groups = [
        {"signature": sig, "case_ids": ids}
        for sig, ids in exact_groups.items()
        if len(ids) > 1
    ]

    ids = list(token_cache)
    seen_pairs: set[tuple[str, str]] = set()
    for i, a in enumerate(ids):
        for b in ids[i + 1 :]:
            pair = tuple(sorted((a, b)))
            if pair in seen_pairs:
                continue
            sim = jaccard(token_cache[a], token_cache[b])
            if sim >= near_duplicate_threshold:
                near_groups.append({"case_ids": list(pair), "jaccard": round(sim, 4)})
                seen_pairs.add(pair)

    cross_split_overlap: list[dict[str, Any]] = []
    for other_name, other_cases in other_splits.items():
        other_sigs = {scenario_signature(c) for c in other_cases}
        overlap = [cid for cid, sig in scenario_sigs.items() if sig in other_sigs]
        if overlap:
            cross_split_overlap.append(
                {"other_split": other_name, "overlapping_case_ids": overlap}
            )

    unique_scenario_ratio = len(exact_groups) / max(len(cases), 1)
    unique_gold_ratio = len(gold_groups) / max(len(cases), 1)

    warnings: list[str] = []
    if unique_scenario_ratio < 0.7:
        warnings.append("HIGH_TEMPLATE_REUSE")
    if unique_scenario_ratio < 0.5:
        warnings.append("LOW_DIVERSITY")
    if exact_duplicate_groups:
        warnings.append("EXACT_DUPLICATE_SCENARIOS")
    if near_groups:
        warnings.append("NEAR_DUPLICATE_SCENARIOS")
    if cross_split_overlap:
        warnings.append("CROSS_SPLIT_OVERLAP")
    if hitl_neg == 0 and hitl_pos > 0:
        warnings.append("NO_NEGATIVE_HITL_CASES")
    if dynamic_cases / max(len(cases), 1) < 0.2:
        warnings.append("INSUFFICIENT_DYNAMIC_CASES")
    max_cat = max(categories.values()) if categories else 0
    if max_cat / max(len(cases), 1) > 0.5:
        warnings.append("CATEGORY_IMBALANCE")

    provenance = [
        c.get("case_id")
        for c in cases
        if not c.get("source_type") and not c.get("source_ref")
    ]
    if provenance:
        warnings.append("MISSING_SOURCE_PROVENANCE")

    quality_status = "ok" if not warnings else "warning"
    dataset_kind = "synthetic_template_based" if split_name == "seed_curated" else "legacy_converted"
    return {
        "schema": "fireagent_bench_dataset_quality_v1",
        "split": split_name,
        "case_count": len(cases),
        "dataset_kind": dataset_kind,
        "curation": {
            "single_curator": split_name == "seed_curated",
            "expert_adjudicated": False,
            "requires_expert_review": split_name == "seed_curated",
        },
        "distributions": {
            "category": dict(categories),
            "severity": dict(severities),
            "language": dict(languages),
            "input_mode": dict(input_modes),
        },
        "label_coverage": {
            "hitl_positive": hitl_pos,
            "hitl_negative": hitl_neg,
            "blocked_action_positive": blocked_pos,
            "dynamic_snapshot_cases": dynamic_cases,
        },
        "duplicate_audit": {
            "exact_duplicate_groups": exact_duplicate_groups,
            "near_duplicate_groups": near_groups,
            "cross_split_overlap": cross_split_overlap,
            "template_cluster_count": len(exact_groups),
            "unique_scenario_ratio": round(unique_scenario_ratio, 4),
            "unique_gold_signature_ratio": round(unique_gold_ratio, 4),
        },
        "quality_status": quality_status,
        "warnings": warnings,
    }
