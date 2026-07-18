from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    LEGACY_PUBLIC_PREDICTIONS,
    LEGACY_PUBLIC_RESULTS_DIR,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.asset_validation import (
    validate_evidence_assets,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import read_json, write_json
from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    add_path_root_arguments,
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)

DEFAULT_PREDICTIONS = LEGACY_PUBLIC_PREDICTIONS
DEFAULT_OUTPUT = LEGACY_PUBLIC_RESULTS_DIR / "evidence_asset_validation.json"


def _predictions(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("predictions"), list):
        return [
            item for item in payload["predictions"] if isinstance(item, dict)
        ]
    raise ValueError(
        "prediction input must be an array or contain a predictions array"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate normalized FireAgent-Bench Normative Rule / Knowledge-Evidence / Operational State assets."
    )
    parser.add_argument(
        "--predictions", type=Path, default=DEFAULT_PREDICTIONS
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    add_path_root_arguments(parser)
    args = parser.parse_args()
    output_root = resolve_output_root(args.output_root)
    artifact_root = resolve_artifact_root(args.artifact_root)
    args.predictions = remap_under_root(
        args.predictions,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    args.output = remap_under_root(
        args.output,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=REPO_ROOT,
    )
    result = validate_evidence_assets(
        _predictions(read_json(args.predictions))
    )
    write_json(args.output, result)
    metrics = result["metrics"]
    print(
        "Evidence asset validation: "
        f"predictions={result['prediction_count']} "
        f"taxonomy={metrics['taxonomy_consistency_rate']:.4f} "
        f"citations={metrics['citation_existence_rate']:.4f} "
        f"action_support={metrics['action_support_coverage']:.4f} "
        f"output={args.output}"
    )


if __name__ == "__main__":
    main()
