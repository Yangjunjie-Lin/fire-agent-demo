from __future__ import annotations

import json
from pathlib import Path

from jsonschema import Draft202012Validator

from fire_agent_demo.shared.paths import REPO_ROOT


SCHEMA_ROOT = REPO_ROOT / "schemas" / "a_cham_method_v1"


def test_all_frozen_method_schemas_are_valid_and_path_independent():
    expected = {
        "actah_graph.schema.json",
        "assurance_event.schema.json",
        "dependency_compilation.schema.json",
        "invalidation_result.schema.json",
        "mode_decision.schema.json",
        "marp_problem.schema.json",
        "marp_solution.schema.json",
        "reverification_result.schema.json",
        "assurance_certificate.schema.json",
        "a_cham_transition.schema.json",
    }
    paths = {item.name for item in SCHEMA_ROOT.glob("*.schema.json")}
    assert paths == expected
    for name in sorted(expected):
        payload = json.loads((SCHEMA_ROOT / name).read_text(encoding="utf-8"))
        Draft202012Validator.check_schema(payload)
        serialized = json.dumps(payload)
        assert "D:" + chr(92) not in serialized
        assert "C:" + chr(92) + "Users" + chr(92) not in serialized


def test_schema_root_is_an_explicit_path_object():
    assert isinstance(SCHEMA_ROOT, Path)
    assert SCHEMA_ROOT.is_dir()
