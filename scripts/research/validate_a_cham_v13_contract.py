"""Validate the frozen v13 research contract. Exit nonzero on any drift."""

from __future__ import annotations

import argparse
from pathlib import Path

from fire_agent_demo.runtime.assurance.pcf.research_contract import (
    validate_research_contract,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("path", nargs="?", type=Path)
    args = parser.parse_args()
    try:
        result = validate_research_contract(args.path)
    except Exception as exc:  # CLI boundary reports schema/YAML failures deterministically.
        print(f"INVALID: {type(exc).__name__}: {exc}")
        return 2
    if not result.valid:
        for error in result.errors:
            print(f"INVALID: {error}")
        return 1
    print("VALID: A-CHAM v13 research contract")
    for theorem, status in result.theorem_statuses.items():
        print(f"{theorem}={status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
