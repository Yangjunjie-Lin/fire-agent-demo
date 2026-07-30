"""Run schema, checksum, provenance, regeneration, and leakage audits."""

from __future__ import annotations

import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmarks.dap_bench.contracts import validate_instance  # noqa: E402
from benchmarks.dap_bench.dataset import load_instances  # noqa: E402
from benchmarks.dap_bench.splits import audit_leakage  # noqa: E402


def main() -> int:
    path = Path("benchmarks/dap_bench/data/v1/gold/instances.jsonl")
    instances = load_instances(path)
    invalid = sum(bool(validate_instance(item)) for item in instances)
    report = audit_leakage(instances, gold_paths=[path])
    payload = {"instances": len(instances), "invalid": invalid, **report.to_dict()}
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return (
        0
        if invalid == 0
        and report.hidden_split_contamination == 0
        and report.exact_duplicate_count == 0
        else 2
    )


if __name__ == "__main__":
    raise SystemExit(main())
