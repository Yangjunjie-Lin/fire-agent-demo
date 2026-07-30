"""Freeze expert-package checksums and the pending-human manifest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

PACKAGE_ROOT = Path(__file__).resolve().parents[1]
if str(PACKAGE_ROOT) not in sys.path:
    sys.path.insert(0, str(PACKAGE_ROOT))

from checksum_policy import sha256_file  # noqa: E402
from validate_annotation_packet import validate_package  # noqa: E402


FIXED_TIME = "2026-07-22T00:00:00+08:00"


def write_json(path: Path, value: Any) -> None:
    path.write_text(
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def freeze(package_root: Path) -> dict[str, Any]:
    validation = validate_package(package_root)
    required = [
        package_root / "annotation_guideline.md",
        package_root / "terminology_guide.md",
        package_root / "annotation_schema.json",
        package_root / "annotation_schema.md",
        package_root / "sampling_protocol.md",
        package_root / "frozen_case_manifest.json",
        package_root / "sampling_report.json",
        package_root / "blind_packet_annotator_a.jsonl",
        package_root / "blind_packet_annotator_b.jsonl",
        package_root / "annotation_form_annotator_a.xlsx",
        package_root / "annotation_form_annotator_b.xlsx",
        package_root / "adjudication_protocol.md",
        package_root / "checksum_policy.py",
    ]
    required.extend(
        sorted(
            item
            for item in (package_root / "scripts").iterdir()
            if item.is_file() and item.suffix in {".py", ".mjs"}
        )
    )
    missing = [str(item) for item in required if not item.exists()]
    if missing:
        raise FileNotFoundError(f"missing freeze targets: {missing}")
    checksums = {
        item.relative_to(package_root).as_posix(): sha256_file(item) for item in required
    }
    write_json(
        package_root / "checksums.json",
        {"schema_version": "expert-package-checksums-v1", "algorithm": "sha256", "files": checksums},
    )
    sampling = json.loads((package_root / "sampling_report.json").read_text(encoding="utf-8"))
    build = json.loads(
        (package_root / "packet_build_metadata.json").read_text(encoding="utf-8")
    )
    manifest = {
        "schema_version": "expert-package-freeze-v1",
        "created_at": FIXED_TIME,
        "created_from_commit": build["created_from_commit"],
        "dataset_version": "dap-bench-v1+phase-a-noop-counterfactual-v1",
        "case_count": sampling["selected_count"],
        "domain_counts": sampling["domain_distribution"],
        "mode_counts": sampling["mode_distribution"],
        "selection_seed": sampling["selection_seed"],
        "case_ids_sha256": sampling["selected_case_ids_hash"],
        "packet_a_sha256": sha256_file(package_root / "blind_packet_annotator_a.jsonl"),
        "packet_b_sha256": sha256_file(package_root / "blind_packet_annotator_b.jsonl"),
        "schema_sha256": sha256_file(package_root / "annotation_schema.json"),
        "guideline_sha256": sha256_file(package_root / "annotation_guideline.md"),
        "gold_leakage_check": validation["gold_leakage_findings"] == 0,
        "prediction_leakage_check": validation["prediction_leakage_findings"] == 0,
        "method_identity_leakage_check": validation[
            "method_identity_leakage_findings"
        ]
        == 0,
        "annotation_execution_status": "PENDING_HUMAN",
        "real_human_annotations": 0,
        "agreement_status": "PENDING",
        "agreement_values": None,
        "paid_api_calls": 0,
        "deepeval_calls": 0,
        "remote_embedding_calls": 0,
    }
    write_json(package_root / "freeze_manifest.json", manifest)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path)
    args = parser.parse_args()
    root = args.package_root or Path(__file__).resolve().parents[1]
    manifest = freeze(root)
    print(json.dumps(manifest, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
