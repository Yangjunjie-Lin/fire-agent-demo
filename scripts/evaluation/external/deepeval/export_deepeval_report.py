#!/usr/bin/env python3
"""Export a lightweight DeepEval report manifest from aggregate outputs."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[4]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from scripts.evaluation.external.deepeval._bootstrap import REPO_ROOT
from scripts.evaluation.external.deepeval._isolation import refuse_forbidden_imports


DEFAULT_INPUT = REPO_ROOT / "outputs" / "evaluation" / "external" / "deepeval"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def export_report(*, input_root: str | Path, output: str | Path | None = None) -> Path:
    refuse_forbidden_imports()
    root = Path(input_root)
    aggregate = root / "aggregate"
    tables = root / "tables"
    csv_files = sorted(aggregate.glob("*.csv")) + sorted(tables.glob("*.csv"))
    report: dict[str, Any] = {
        "schema_version": "external-deepeval-report-v1",
        "created_at": _utc_now(),
        "input_root": root.as_posix(),
        "csv_artifacts": [path.as_posix() for path in csv_files],
        "run_index": None,
        "notes": [
            "Artifact-only export; does not re-run Judge or pipeline.",
            "Formal paper claims require separate calibration + human labels.",
        ],
    }
    index_path = root / "manifests" / "deepeval_run_index.json"
    if index_path.is_file():
        report["run_index"] = json.loads(index_path.read_text(encoding="utf-8"))
    target = Path(output) if output else root / "manifests" / "deepeval_report.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default=str(DEFAULT_INPUT))
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    path = export_report(input_root=args.input, output=args.output)
    print(path.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
