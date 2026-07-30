"""Validate one serialized Proof-Commitment Frontier fixture."""

from __future__ import annotations

import argparse
from pathlib import Path

from fire_agent_demo.runtime.assurance.pcf.serialization import frontier_from_json
from fire_agent_demo.runtime.assurance.pcf.validation import validate_frontier


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    try:
        frontier = frontier_from_json(args.fixture.read_text(encoding="utf-8"))
        validate_frontier(frontier)
    except Exception as exc:
        print(f"INVALID: {type(exc).__name__}: {exc}")
        return 1
    print(f"VALID: {frontier.pcf_id} {frontier.canonical_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
