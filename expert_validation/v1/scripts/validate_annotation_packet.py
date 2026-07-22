"""Validate frozen blind packets, aliasing, leakage, and annotation workbooks."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
from typing import Any
import zipfile


ALIAS_PATTERN = re.compile(r"^[AB]202607-[0-9]{3}$")
FORBIDDEN_KEY_PARTS = (
    "gold",
    "prediction",
    "expected",
    "baseline",
    "method_name",
    "evaluator",
    "experiment_score",
    "oracle",
    "source_layer",
    "generator_version",
    "release_verdict",
    "repair_status",
    "hard_blocker",
)
FORBIDDEN_VALUE_PATTERNS = (
    re.compile(r"\ba-?cham\b", re.IGNORECASE),
    re.compile(r"\bfireagent\b", re.IGNORECASE),
    re.compile(r"\bbaseline prediction\b", re.IGNORECASE),
    re.compile(r"\bmodel prediction\b", re.IGNORECASE),
    re.compile(r"\bbenchmark gold\b", re.IGNORECASE),
    re.compile(r"\bexpected mode\b", re.IGNORECASE),
)


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def stable_hash(value: Any) -> str:
    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def leakage_findings(value: Any, path: str = "$") -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    if isinstance(value, dict):
        for key, child in value.items():
            lowered = key.lower()
            if any(fragment in lowered for fragment in FORBIDDEN_KEY_PARTS):
                findings.append({"path": f"{path}.{key}", "type": "forbidden_key"})
            findings.extend(leakage_findings(child, f"{path}.{key}"))
    elif isinstance(value, list):
        for index, child in enumerate(value):
            findings.extend(leakage_findings(child, f"{path}[{index}]"))
    elif isinstance(value, str):
        for pattern in FORBIDDEN_VALUE_PATTERNS:
            if pattern.search(value):
                findings.append(
                    {"path": path, "type": "forbidden_value", "pattern": pattern.pattern}
                )
    return findings


def visible_payload(row: dict[str, Any]) -> dict[str, Any]:
    result = json.loads(json.dumps(row))
    result.pop("annotator_case_id", None)
    if isinstance(result.get("annotation"), dict):
        result["annotation"].pop("annotator_case_id", None)
    return result


def workbook_text(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        chunks = [
            archive.read(name).decode("utf-8", errors="ignore")
            for name in archive.namelist()
            if name.endswith(".xml")
        ]
    return "\n".join(chunks)


def validate_package(package_root: Path) -> dict[str, Any]:
    packet_a = load_jsonl(package_root / "blind_packet_annotator_a.jsonl")
    packet_b = load_jsonl(package_root / "blind_packet_annotator_b.jsonl")
    alias_map = json.loads(
        (package_root / "internal" / "blind_alias_map.json").read_text(encoding="utf-8")
    )["records"]
    if len(packet_a) != 120 or len(packet_b) != 120 or len(alias_map) != 120:
        raise ValueError("both packets and alias map must contain 120 records")
    map_a = {item["packet_a_alias"]: item["underlying_case_id"] for item in alias_map}
    map_b = {item["packet_b_alias"]: item["underlying_case_id"] for item in alias_map}
    aliases_a = [item["annotator_case_id"] for item in packet_a]
    aliases_b = [item["annotator_case_id"] for item in packet_b]
    if len(set(aliases_a)) != 120 or len(set(aliases_b)) != 120:
        raise ValueError("packet aliases must be unique")
    if any(not ALIAS_PATTERN.fullmatch(alias) for alias in aliases_a + aliases_b):
        raise ValueError("invalid blinded alias")
    if set(aliases_a) != set(map_a) or set(aliases_b) != set(map_b):
        raise ValueError("packet aliases do not match controlled alias map")
    order_a = [map_a[alias] for alias in aliases_a]
    order_b = [map_b[alias] for alias in aliases_b]
    if set(order_a) != set(order_b):
        raise ValueError("packets do not contain the same underlying cases")
    if order_a == order_b:
        raise ValueError("packet order must differ")
    by_case_a = {
        map_a[row["annotator_case_id"]]: stable_hash(visible_payload(row)) for row in packet_a
    }
    by_case_b = {
        map_b[row["annotator_case_id"]]: stable_hash(visible_payload(row)) for row in packet_b
    }
    if by_case_a != by_case_b:
        raise ValueError("underlying visible case payloads differ between packets")
    findings = leakage_findings(packet_a) + leakage_findings(packet_b)
    workbook_findings: list[dict[str, str]] = []
    for name in ("annotation_form_annotator_a.xlsx", "annotation_form_annotator_b.xlsx"):
        workbook = package_root / name
        if not workbook.exists():
            continue
        text = workbook_text(workbook)
        for pattern in FORBIDDEN_VALUE_PATTERNS:
            if pattern.search(text):
                workbook_findings.append(
                    {"path": name, "type": "forbidden_value", "pattern": pattern.pattern}
                )
    if findings or workbook_findings:
        raise ValueError(f"leakage findings: {findings + workbook_findings}")
    return {
        "status": "PASS",
        "packet_a_cases": len(packet_a),
        "packet_b_cases": len(packet_b),
        "same_underlying_cases": True,
        "different_order": True,
        "different_aliases": set(aliases_a).isdisjoint(aliases_b),
        "gold_leakage_findings": 0,
        "prediction_leakage_findings": 0,
        "method_identity_leakage_findings": 0,
        "visible_payload_match": True,
        "packet_a_payload_sha256": stable_hash(packet_a),
        "packet_b_payload_sha256": stable_hash(packet_b),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path)
    args = parser.parse_args()
    package_root = args.package_root or Path(__file__).resolve().parents[1]
    print(json.dumps(validate_package(package_root), sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
