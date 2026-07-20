#!/usr/bin/env python3
"""Audit research splits for cross-split duplication and held-out exposure."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable, Mapping


HELDOUT_NAMES = frozenset({"heldout_internal", "heldout_external"})
VISIBLE_FIELDS = (
    "input", "prompt", "agent_input", "incident", "scenario", "question",
    "normalized_input", "retrieval_context", "evidence",
)
FORBIDDEN_AGENT_KEYS = frozenset({
    "gold", "expected_output", "judge_rubric", "rubric", "judge_score",
    "human_label", "release_label",
})


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.is_file():
        return rows
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        value = json.loads(line)
        if not isinstance(value, dict):
            raise ValueError(f"{path}:{number}: case must be an object")
        rows.append(value)
    return rows


def _normalize(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
    return " ".join(re.findall(r"[\w]+", text.casefold(), flags=re.UNICODE))


def _visible_payload(case: Mapping[str, Any]) -> dict[str, Any]:
    return {key: case[key] for key in VISIBLE_FIELDS if key in case}


def _scenario_text(case: Mapping[str, Any]) -> str:
    visible = _visible_payload(case)
    if visible:
        return _normalize(visible)
    return _normalize({
        key: value for key, value in case.items()
        if key not in {"case_id", "split", "gold", "expected_output", "annotation"}
    })


def _template(text: str) -> str:
    tokens = []
    for token in text.split():
        if any(character.isdigit() for character in token) or len(token) >= 24:
            tokens.append("<value>")
        else:
            tokens.append(token)
    return " ".join(tokens)


def _walk_keys(value: Any) -> Iterable[str]:
    if isinstance(value, Mapping):
        for key, child in value.items():
            yield str(key).casefold()
            yield from _walk_keys(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk_keys(child)


def _evidence_tokens(case: Mapping[str, Any]) -> set[str]:
    tokens: set[str] = set()
    for key in ("evidence_ids", "supporting_evidence_ids", "retrieval_context", "evidence"):
        value = case.get(key)
        if isinstance(value, list):
            for item in value:
                if isinstance(item, Mapping):
                    identity = item.get("chunk_id") or item.get("evidence_id") or item.get("source_id")
                    content = item.get("text") or item.get("content")
                    if identity:
                        tokens.add(f"id:{identity}")
                    if content:
                        tokens.add("sha:" + hashlib.sha256(_normalize(content).encode("utf-8")).hexdigest())
                elif item:
                    tokens.add(f"id:{item}")
    return tokens


def _gold_exposed(case: Mapping[str, Any]) -> bool:
    visible = _visible_payload(case)
    if set(_walk_keys(visible)) & FORBIDDEN_AGENT_KEYS:
        return True
    visible_text = _normalize(visible)
    gold = case.get("gold", case.get("expected_output"))
    if not visible_text or gold is None:
        return False
    candidates: list[str] = []
    if isinstance(gold, Mapping):
        for value in gold.values():
            if isinstance(value, str) and len(_normalize(value)) >= 16:
                candidates.append(_normalize(value))
    elif isinstance(gold, str) and len(_normalize(gold)) >= 16:
        candidates.append(_normalize(gold))
    return any(candidate and candidate in visible_text for candidate in candidates)


def validate_dataset_leakage(
    dataset_root: str | Path,
    *,
    semantic_threshold: float = 0.90,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    root = Path(dataset_root)
    cases_dir = root / "cases" if (root / "cases").is_dir() else root
    split_paths = {path.stem: path for path in sorted(cases_dir.glob("*.jsonl"))}
    split_rows = {name: _read_jsonl(path) for name, path in split_paths.items()}
    indexed = [
        (split, str(case.get("case_id") or f"{split}:{index}"), case, _scenario_text(case))
        for split, rows in split_rows.items()
        for index, case in enumerate(rows, start=1)
    ]
    exact: list[dict[str, str]] = []
    near: list[dict[str, Any]] = []
    templates: list[dict[str, str]] = []
    evidence_overlap: list[dict[str, Any]] = []
    for left_index, left in enumerate(indexed):
        for right in indexed[left_index + 1:]:
            if left[0] == right[0]:
                continue
            if left[3] and left[3] == right[3]:
                exact.append({"left_split": left[0], "left_case_id": left[1], "right_split": right[0], "right_case_id": right[1]})
            elif left[3] and right[3]:
                similarity = SequenceMatcher(None, left[3], right[3]).ratio()
                if similarity >= semantic_threshold:
                    near.append({"left_split": left[0], "left_case_id": left[1], "right_split": right[0], "right_case_id": right[1], "similarity": similarity})
            if left[3] and _template(left[3]) == _template(right[3]):
                templates.append({"left_split": left[0], "left_case_id": left[1], "right_split": right[0], "right_case_id": right[1]})
            overlap = sorted(_evidence_tokens(left[2]) & _evidence_tokens(right[2]))
            if overlap:
                evidence_overlap.append({"left_split": left[0], "left_case_id": left[1], "right_split": right[0], "right_case_id": right[1], "overlap": overlap})

    heldout_rows = [item for item in indexed if item[0] in HELDOUT_NAMES or item[0].startswith("heldout")]
    gold_exposure = [item[1] for item in heldout_rows if _gold_exposed(item[2])]
    exposure_pattern = re.compile(r"held[\s_-]*out|test[\s_-]*private|expected[\s_-]*output|gold[\s_-]*label", re.IGNORECASE)
    prompt_exposure = [
        item[1] for item in heldout_rows
        if exposure_pattern.search(json.dumps(_visible_payload(item[2]), ensure_ascii=False))
    ]
    duplicate_case_ids = len(indexed) - len({item[1] for item in indexed})
    report = {
        "schema_version": "research-dataset-leakage-report-v1",
        "split_count": len(split_rows),
        "case_count": len(indexed),
        "exact_duplicate_count": len(exact),
        "semantic_near_duplicate_count": len(near),
        "template_overlap_count": len(templates),
        "evidence_overlap_count": len(evidence_overlap),
        "evidence_overlap_report": evidence_overlap,
        "gold_exposure_count": len(gold_exposure),
        "heldout_prompt_exposure_count": len(prompt_exposure),
        "duplicate_case_id_count": duplicate_case_ids,
        "exact_duplicates": exact,
        "semantic_near_duplicates": near,
        "template_overlaps": templates,
        "gold_exposure_case_ids": gold_exposure,
        "heldout_prompt_exposure_case_ids": prompt_exposure,
        "semantic_threshold": semantic_threshold,
    }
    report["valid"] = bool(
        report["exact_duplicate_count"] == 0
        and report["semantic_near_duplicate_count"] == 0
        and report["gold_exposure_count"] == 0
        and report["heldout_prompt_exposure_count"] == 0
        and report["duplicate_case_id_count"] == 0
    )
    if output_path is not None:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(report, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset_root")
    parser.add_argument("--output")
    parser.add_argument("--semantic-threshold", type=float, default=0.90)
    args = parser.parse_args(argv)
    report = validate_dataset_leakage(
        args.dataset_root,
        semantic_threshold=args.semantic_threshold,
        output_path=args.output,
    )
    print(json.dumps(report, sort_keys=True))
    return 0 if report["valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
