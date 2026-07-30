"""Validate the frozen, fail-closed CCCS v1 research contract."""

from __future__ import annotations

import argparse
from pathlib import Path

from fire_agent_demo.research.a_cham_cccs.research_contract import validate_contract


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        result = validate_contract(args.path)
    except Exception as exc:
        print(f"INVALID: {type(exc).__name__}: {exc}")
        return 2
    if not result.valid:
        for error in result.errors:
            print(f"INVALID: {error}")
        return 1
    print("VALID: A-CHAM-CCCS v1 research contract")
    for theorem, status in result.theorem_targets.items():
        print(f"{theorem}={status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

