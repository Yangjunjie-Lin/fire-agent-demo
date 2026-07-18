from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from fire_agent_demo.shared.paths import REPO_ROOT


OUTPUT_ROOT = REPO_ROOT / "outputs" / "assurance" / "release"


def _load(name: str) -> dict:
    return json.loads((OUTPUT_ROOT / name).read_text(encoding="utf-8"))


def test_release_gate_emits_canonical_metadata_with_legacy_identity() -> None:
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/evaluation/assurance/run_release_development_gate.py",
        ],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr

    benchmark = _load("benchmark_results.json")
    assert benchmark["schema_version"] == "output-assurance-benchmark-v1"
    assert benchmark["output_assurance_development_gate"] == "passed"
    assert "m3_development_gate" not in benchmark
    assert benchmark["compatibility"] == {
        "legacy_gate_field": "m3_development_gate",
        "legacy_schema_version": "composer-final-gate-m3-benchmark-v1",
    }
    assert all(item["canonical_case_id"] for item in benchmark["results"])
    assert all(item["case_id"] for item in benchmark["results"])

    expected_schemas = {
        "attack_results.json": "output-assurance-attacks-v1",
        "metamorphic_results.json": "output-assurance-metamorphic-v1",
        "ablation_results.json": "output-assurance-ablations-v1",
        "baseline_comparison.json": "output-assurance-real-v2-baseline-v1",
        "stage_report.json": "output-assurance-stage-report-v1",
    }
    for name, schema in expected_schemas.items():
        assert _load(name)["schema_version"] == schema

    ablations = _load("ablation_results.json")
    assert ablations["variants"][0]["variant"] == "OUTPUT_ASSURANCE_FULL"
    assert all(
        item["variant"].startswith(("OUTPUT_ASSURANCE_", "LEGACY_"))
        for item in ablations["variants"]
    )


def test_legacy_runner_is_deprecated_and_not_exported() -> None:
    from fire_agent_demo.control_planes.evaluation.assurance import fixtures

    assert "run_m3" not in fixtures.__all__
    assert callable(fixtures.run_m3)
    with pytest.warns(DeprecationWarning, match="planned removal in v1.0"):
        fixtures.run_m3(fixtures.make_context())
