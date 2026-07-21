"""Materialize and freeze DAP-Bench v1."""

from __future__ import annotations

from benchmarks.dap_bench.dataset import build_instances, write_dataset
from benchmarks.dap_bench.release import freeze_release


def main() -> int:
    instances = build_instances()
    write_dataset(instances, "benchmarks/dap_bench/data/v1")
    freeze_release(data_root="benchmarks/dap_bench/data/v1", release_root="benchmarks/dap_bench/releases/v1")
    print(f"Generated {len(instances)} DAP-Bench instances")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
