"""Materialize and freeze DAP-Bench v1."""

from __future__ import annotations

from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from benchmarks.dap_bench.dataset import build_instances, write_dataset  # noqa: E402
from benchmarks.dap_bench.release import freeze_release  # noqa: E402


def main() -> int:
    instances = build_instances()
    write_dataset(instances, "benchmarks/dap_bench/data/v1")
    freeze_release(
        data_root="benchmarks/dap_bench/data/v1",
        release_root="benchmarks/dap_bench/releases/v1",
    )
    print(f"Generated {len(instances)} DAP-Bench instances")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
