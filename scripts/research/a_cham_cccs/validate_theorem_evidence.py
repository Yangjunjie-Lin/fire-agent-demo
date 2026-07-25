"""Validate the mutable CCCS theorem evidence registry."""

from fire_agent_demo.research.a_cham_cccs.research_contract import (
    validate_theorem_evidence_registry,
)


def main() -> int:
    result = validate_theorem_evidence_registry()
    if not result.valid:
        for error in result.errors:
            print(f"INVALID: {error}")
        return 1
    print("VALID: A-CHAM-CCCS v1 theorem evidence registry")
    for target, status in result.statuses.items():
        print(f"{target}={status}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
