from __future__ import annotations

import argparse
from pathlib import Path
import shutil
from typing import Any

from fire_agent_demo.control_planes.evaluation.real_comparison_v1.core import (
    now,
    read_jsonl,
    sha256_file,
    write_json,
    write_jsonl,
)


CHECKPOINT_FILES = (
    "per_case_scores.jsonl",
    "judge_call_receipts.jsonl",
    "redacted_judge_responses.jsonl",
    "completed_cache.json",
    "judge_failures.jsonl",
)


def _metric_key(row: dict[str, Any]) -> tuple[str, str, str]:
    return (
        str(row.get("system_id") or ""),
        str(row.get("case_id") or ""),
        str(row.get("metric_id") or ""),
    )


def quarantine_protocol_drift(
    deepeval_root: Path,
    *,
    expected_provider: str,
    expected_model: str,
    expected_protocol: str,
    quarantine_id: str,
) -> dict[str, Any]:
    root = deepeval_root.resolve()
    quarantine = root / "quarantine" / quarantine_id
    if quarantine.exists():
        raise FileExistsError(f"quarantine already exists: {quarantine_id}")
    quarantine.mkdir(parents=True)

    before_checksums: dict[str, str] = {}
    for name in CHECKPOINT_FILES:
        source = root / name
        if source.is_file():
            before_checksums[name] = sha256_file(source)
            shutil.copyfile(source, quarantine / name)

    receipts = read_jsonl(root / "judge_call_receipts.jsonl")
    expected_receipts: list[dict[str, Any]] = []
    drift_receipts: list[dict[str, Any]] = []
    for receipt in receipts:
        identity = (
            str(receipt.get("provider_id") or ""),
            str(receipt.get("actual_response_model") or ""),
            str(receipt.get("protocol") or ""),
        )
        if identity == (expected_provider, expected_model, expected_protocol):
            expected_receipts.append(receipt)
        else:
            drift_receipts.append(receipt)
    if not drift_receipts:
        raise RuntimeError("no Judge protocol drift receipts found")

    drift_keys = {_metric_key(receipt) for receipt in drift_receipts}
    rows = read_jsonl(root / "per_case_scores.jsonl")
    retained_rows = [row for row in rows if _metric_key(row) not in drift_keys]
    removed_rows = [row for row in rows if _metric_key(row) in drift_keys]

    responses = read_jsonl(root / "redacted_judge_responses.jsonl")
    drift_request_ids = {
        str(receipt.get("request_id"))
        for receipt in drift_receipts
        if receipt.get("request_id")
    }
    retained_responses = [
        row for row in responses if str(row.get("request_id")) not in drift_request_ids
    ]
    drift_responses = [
        row for row in responses if str(row.get("request_id")) in drift_request_ids
    ]

    write_jsonl(quarantine / "drift_receipts.jsonl", drift_receipts)
    write_jsonl(quarantine / "drift_responses.jsonl", drift_responses)
    write_jsonl(quarantine / "removed_final_metric_rows.jsonl", removed_rows)
    write_jsonl(root / "judge_call_receipts.jsonl", expected_receipts)
    write_jsonl(root / "redacted_judge_responses.jsonl", retained_responses)
    write_jsonl(root / "per_case_scores.jsonl", retained_rows)
    # Completed rows remain authoritative and are skipped on resume. The cache
    # is reset because its hash keys intentionally hide the Judge identity.
    write_json(root / "completed_cache.json", {})

    report = {
        "schema_version": "judge-protocol-drift-quarantine-v1",
        "created_at": now(),
        "quarantine_id": quarantine_id,
        "expected_identity": {
            "provider_id": expected_provider,
            "model": expected_model,
            "protocol": expected_protocol,
        },
        "receipt_count_before": len(receipts),
        "retained_expected_receipts": len(expected_receipts),
        "quarantined_drift_receipts": len(drift_receipts),
        "drift_metric_units": len(drift_keys),
        "removed_final_metric_rows": len(removed_rows),
        "retained_final_metric_rows": len(retained_rows),
        "quarantined_responses": len(drift_responses),
        "history_preserved": True,
        "before_checksums": before_checksums,
        "canonical_receipts_uniform": all(
            (
                row.get("provider_id"),
                row.get("actual_response_model"),
                row.get("protocol"),
            ) == (expected_provider, expected_model, expected_protocol)
            for row in expected_receipts
        ),
    }
    write_json(root / "judge_protocol_drift_quarantine.json", report)
    write_json(quarantine / "quarantine_manifest.json", report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Quarantine an interrupted resume that changed the frozen Judge identity."
    )
    parser.add_argument("--deepeval-root", type=Path, required=True)
    parser.add_argument("--expected-provider", required=True)
    parser.add_argument("--expected-model", required=True)
    parser.add_argument("--expected-protocol", required=True)
    parser.add_argument("--quarantine-id", required=True)
    args = parser.parse_args()
    report = quarantine_protocol_drift(
        args.deepeval_root,
        expected_provider=args.expected_provider,
        expected_model=args.expected_model,
        expected_protocol=args.expected_protocol,
        quarantine_id=args.quarantine_id,
    )
    print(
        f"quarantined_receipts={report['quarantined_drift_receipts']} "
        f"removed_metric_rows={report['removed_final_metric_rows']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
