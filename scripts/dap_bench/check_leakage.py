"""Run schema, checksum, provenance, regeneration, and leakage audits."""

from __future__ import annotations

import json
from pathlib import Path

from benchmarks.dap_bench.contracts import validate_instance
from benchmarks.dap_bench.dataset import load_instances
from benchmarks.dap_bench.splits import audit_leakage


def main() -> int:
    path = Path("benchmarks/dap_bench/data/v1/gold/instances.jsonl")
    instances = load_instances(path)
    invalid = sum(bool(validate_instance(item)) for item in instances)
    report = audit_leakage(instances, gold_paths=[path])
    payload = {"instances": len(instances), "invalid": invalid, **report.to_dict()}
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0 if invalid == 0 and report.hidden_split_contamination == 0 and report.exact_duplicate_count == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
