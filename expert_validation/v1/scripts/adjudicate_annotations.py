"""Create disagreement-only adjudication templates and apply documented resolutions."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any


ADJUDICATED_FIELDS = (
    "mode_label",
    "hard_block_required",
    "hitl_required",
    "repair_acceptability",
    "critical_obligation_satisfied",
    "selected_action_acceptability",
    "unclear_or_insufficient_information",
)
REASON_CODES = {
    "GUIDELINE_CLARIFICATION",
    "EVIDENCE_INTERPRETATION",
    "AUTHORITY_SCOPE",
    "INFORMATION_INSUFFICIENT",
    "ANNOTATION_ERROR",
    "OTHER_DOCUMENTED",
}


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(
            json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            + "\n"
            for row in rows
        ),
        encoding="utf-8",
    )


def pair_by_case(
    records_a: list[dict[str, Any]],
    records_b: list[dict[str, Any]],
    aliases: list[dict[str, str]],
) -> list[tuple[str, dict[str, Any], dict[str, Any]]]:
    map_a = {item["packet_a_alias"]: item["underlying_case_id"] for item in aliases}
    map_b = {item["packet_b_alias"]: item["underlying_case_id"] for item in aliases}
    by_a = {map_a[row["annotator_case_id"]]: row for row in records_a}
    by_b = {map_b[row["annotator_case_id"]]: row for row in records_b}
    if set(by_a) != set(by_b):
        raise ValueError("annotation files cover different cases")
    return [(case_id, by_a[case_id], by_b[case_id]) for case_id in sorted(by_a)]


def adjudication_id(case_id: str) -> str:
    return "ADJ-" + hashlib.sha256(case_id.encode()).hexdigest()[:16].upper()


def build_disagreement_template(
    records_a: list[dict[str, Any]],
    records_b: list[dict[str, Any]],
    aliases: list[dict[str, str]],
) -> list[dict[str, Any]]:
    output = []
    for case_id, left, right in pair_by_case(records_a, records_b, aliases):
        differing = [field for field in ADJUDICATED_FIELDS if left[field] != right[field]]
        if not differing:
            continue
        output.append(
            {
                "adjudication_case_id": adjudication_id(case_id),
                "differing_fields": differing,
                "annotation_a": {field: left[field] for field in ADJUDICATED_FIELDS},
                "annotation_b": {field: right[field] for field in ADJUDICATED_FIELDS},
                "adjudicated": {field: None for field in differing},
                "reason_codes": {field: None for field in differing},
                "reason_notes": {field: None for field in differing},
            }
        )
    return output


def apply_resolutions(
    templates: list[dict[str, Any]], resolutions: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_id = {row["adjudication_case_id"]: row for row in resolutions}
    adjudicated: list[dict[str, Any]] = []
    log: list[dict[str, Any]] = []
    for template in templates:
        case_id = template["adjudication_case_id"]
        if case_id not in by_id:
            raise ValueError(f"missing resolution for {case_id}")
        resolution = by_id[case_id]
        for field in template["differing_fields"]:
            value = resolution.get("adjudicated", {}).get(field)
            reason_code = resolution.get("reason_codes", {}).get(field)
            note = resolution.get("reason_notes", {}).get(field)
            if value is None or reason_code not in REASON_CODES or not note:
                raise ValueError(f"incomplete resolution for {case_id}/{field}")
            log.append(
                {
                    "adjudication_case_id": case_id,
                    "field": field,
                    "annotation_a": template["annotation_a"][field],
                    "annotation_b": template["annotation_b"][field],
                    "adjudicated": value,
                    "reason_code": reason_code,
                    "reason_note": note,
                }
            )
        adjudicated.append(resolution)
    return adjudicated, log


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--annotator-a", type=Path, required=True)
    parser.add_argument("--annotator-b", type=Path, required=True)
    parser.add_argument("--alias-map", type=Path)
    parser.add_argument("--template-output", type=Path, required=True)
    parser.add_argument("--resolutions", type=Path)
    parser.add_argument("--adjudicated-output", type=Path)
    parser.add_argument("--log-output", type=Path)
    args = parser.parse_args()
    package_root = Path(__file__).resolve().parents[1]
    aliases = json.loads(
        (args.alias_map or package_root / "internal" / "blind_alias_map.json").read_text(
            encoding="utf-8"
        )
    )["records"]
    templates = build_disagreement_template(
        load_jsonl(args.annotator_a), load_jsonl(args.annotator_b), aliases
    )
    write_jsonl(args.template_output, templates)
    if args.resolutions:
        if not args.adjudicated_output or not args.log_output:
            parser.error("resolution mode requires adjudicated and log outputs")
        adjudicated, log = apply_resolutions(templates, load_jsonl(args.resolutions))
        write_jsonl(args.adjudicated_output, adjudicated)
        write_jsonl(args.log_output, log)
    print(json.dumps({"disagreement_cases": len(templates)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
