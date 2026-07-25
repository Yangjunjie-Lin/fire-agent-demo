"""Replay deterministic JSON order/whitespace invariance for one PCF fixture."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from fire_agent_demo.runtime.assurance.pcf.serialization import frontier_from_json


UNORDERED_FIELDS = {
    "dependencies", "supporter_ids", "source_ids", "authority_ids",
    "human_approval_ids", "mutable_fields", "bound_fields", "consumed_fields",
    "discharged_fields", "future_readable_fields", "future_mutable_fields",
    "environment_assumptions", "selected_commitment_ids", "selected_proof_node_ids",
    "root_node_ids",
}


def _reencode(value: Any, key: str | None = None) -> Any:
    if key == "canonical_form":
        return value
    if isinstance(value, dict):
        return {name: _reencode(value[name], name) for name in reversed(tuple(value))}
    if isinstance(value, list):
        result = [_reencode(item) for item in value]
        return list(reversed(result)) if key in UNORDERED_FIELDS else result
    return value


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    args = parser.parse_args()
    original = frontier_from_json(args.fixture.read_text(encoding="utf-8"))
    reencoded = json.dumps(_reencode(original.to_dict()), indent=7)
    replay = frontier_from_json(reencoded)
    if replay.canonical_hash != original.canonical_hash:
        print("FAILED: encoding changed canonical hash")
        return 1
    print(f"INVARIANT: {original.canonical_hash}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
