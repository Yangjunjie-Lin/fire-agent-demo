"""Export a deterministic shadow artifact from a serialized full history."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from fire_agent_demo.runtime.assurance.pcf import (
    FrontierSelectionProvenance,
    FullCertificationHistory,
    compile_explicit_pcf,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    history = FullCertificationHistory.from_dict(
        json.loads(args.history.read_text(encoding="utf-8"))
    )
    if args.selection is None:
        payload = {
            "status": "PCF_NOT_COMPILED",
            "history_id": history.history_id,
            "reason_codes": ["EXPLICIT_FRONTIER_SELECTION_REQUIRED"],
            "real_world_execution_allowed": False,
            "allow_persist": False,
        }
    else:
        selection = FrontierSelectionProvenance.from_dict(
            json.loads(args.selection.read_text(encoding="utf-8"))
        )
        frontier = compile_explicit_pcf(history, selection)
        payload = {
            "status": "PCF_COMPILED",
            "history_id": history.history_id,
            "pcf": frontier.to_dict(),
            "real_world_execution_allowed": False,
            "allow_persist": False,
        }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, sort_keys=True, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
