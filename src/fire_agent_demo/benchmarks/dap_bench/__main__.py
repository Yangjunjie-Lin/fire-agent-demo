"""Run DAP-Bench from an editable installation without a manual PYTHONPATH."""

from __future__ import annotations

from pathlib import Path
import sys


def _repository_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "benchmarks" / "dap_bench" / "runners" / "run.py").is_file():
            return parent
    raise RuntimeError("DAP-Bench repository checkout is unavailable")


def main() -> int:
    root = _repository_root()
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from benchmarks.dap_bench.runners.run import main as benchmark_main

    return benchmark_main()


if __name__ == "__main__":
    raise SystemExit(main())
