from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from _bootstrap import ROOT

from fire_agent_demo.control_planes.evaluation.escp.methods import IMPLEMENTED_CAUSAL_RUNNERS


def _fingerprint(payload: Any) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", nargs="+", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--cases", default="benchmarks/fireagent_bench_v1/cases/dev.jsonl")
    parser.add_argument("--case-limit", type=int, default=0)
    parser.add_argument(
        "--methods",
        nargs="*",
        choices=tuple(IMPLEMENTED_CAUSAL_RUNNERS),
        default=list(IMPLEMENTED_CAUSAL_RUNNERS),
    )
    args = parser.parse_args()
    cases_path = ROOT / args.cases
    cases = [
        json.loads(line)
        for line in cases_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    if args.case_limit:
        cases = cases[: args.case_limit]
    case_ids = [str(item.get("case_id")) for item in cases]
    case_set_hash = _fingerprint(case_ids)
    method_set_hash = _fingerprint(sorted(args.methods))
    expected_keys = {
        f"{method}:{case_id}" for method in args.methods for case_id in case_ids
    }
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    duplicate_keys: list[str] = []
    for raw_path in args.inputs:
        path = Path(raw_path) if Path(raw_path).is_absolute() else ROOT / raw_path
        checkpoint = _read(path)
        if checkpoint.get("case_set_hash") != case_set_hash:
            raise SystemExit(f"checkpoint case set mismatch: {path}")
        for row in checkpoint.get("rows", []):
            key = str(row.get("run_key") or "")
            if key in seen:
                duplicate_keys.append(key)
                continue
            seen.add(key)
            rows.append(row)
    missing = sorted(expected_keys - seen)
    extra = sorted(seen - expected_keys)
    if duplicate_keys or missing or extra:
        raise SystemExit(json.dumps({
            "duplicate_count": len(duplicate_keys),
            "missing_count": len(missing),
            "extra_count": len(extra),
            "duplicate_examples": duplicate_keys[:5],
            "missing_examples": missing[:5],
            "extra_examples": extra[:5],
        }, indent=2))
    rows.sort(key=lambda item: (
        args.methods.index(str(item.get("method_id"))),
        case_ids.index(str(item.get("case_id"))),
    ))
    completed = {str(item["run_key"]): True for item in rows}
    output = Path(args.output) if Path(args.output).is_absolute() else ROOT / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({
        "schema_version": "escp-ablation-checkpoint-v1",
        "case_set_hash": case_set_hash,
        "method_set_hash": method_set_hash,
        "completed": completed,
        "rows": rows,
    }, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    failed = sum(item.get("method_status") == "failed" for item in rows)
    print(json.dumps({
        "method_count": len(args.methods),
        "case_count": len(case_ids),
        "expected_run_count": len(expected_keys),
        "merged_run_count": len(rows),
        "failed_run_count": failed,
        "output": str(output),
    }, indent=2))
    return 0


raise SystemExit(main())
