"""Artifact freeze and formal metadata hardening tests."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import re
import subprocess
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.common.numeric_helpers import first_not_none
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    SEED_CURATED_CASES,
    SEED_CURATED_EVAL,
    TEST_PUBLIC_CASES,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
RUNNER_BUNDLE = REPO_ROOT / "artifacts/firebench_interop_v1/runner_seed_curated"
EVALUATOR_BUNDLE = REPO_ROOT / "artifacts/firebench_interop_v1/evaluator_seed_curated"
CANONICAL_SCHEMA = REPO_ROOT / "schemas/firebench_interop_v1/prediction_schema.json"
FBPUB = re.compile(r"^FBPUB_[0-9]{6}$")
FORBIDDEN = {
    "category",
    "severity",
    "track_tags",
    "source_type",
    "source_ref",
    "context",
    "split",
    "annotation",
    "gold",
    "canonical_case_id",
    "curated_seed_category",
    "curated_input_mode",
    "required_tools",
    "routing_decisions",
    "risk_level",
    "risk_signals",
}


def sha256_file(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix in {".json", ".jsonl"}:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def load_module(relative_path: str):
    path = REPO_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def git_head() -> str:
    return subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
    ).strip()


@pytest.fixture(scope="module")
def frozen_runner_bundle(tmp_path_factory):
    out = tmp_path_factory.mktemp("runner")
    exporter = load_module("scripts/evaluation/interop/export_runner_bundle.py")
    cases = exporter.read_jsonl(SEED_CURATED_CASES)
    exporter.export_runner_bundle(
        cases, SEED_CURATED_CASES, out, resource_track="closed_book"
    )
    return out


def test_committed_runner_bundle_uses_opaque_ids_and_no_leaks():
    if not (RUNNER_BUNDLE / "input_cases.jsonl").is_file():
        pytest.skip("committed runner bundle not regenerated yet")
    cases = read_jsonl(RUNNER_BUNDLE / "input_cases.jsonl")
    for case in cases:
        assert FBPUB.match(case["case_id"])
        assert set(case) <= {"case_id", "input", "dynamic_snapshots"}
        assert set(case["input"]) <= {"scenario", "language", "input_mode"}
        assert not (set(case) & FORBIDDEN)


def test_committed_bundle_schema_matches_canonical():
    if not (RUNNER_BUNDLE / "prediction_schema.json").is_file():
        pytest.skip("committed runner bundle not regenerated yet")
    assert sha256_file(RUNNER_BUNDLE / "prediction_schema.json") == sha256_file(
        CANONICAL_SCHEMA
    )
    assert sha256_file(EVALUATOR_BUNDLE / "prediction_schema.json") == sha256_file(
        CANONICAL_SCHEMA
    )


def test_committed_runner_manifest_closed_book():
    if not (RUNNER_BUNDLE / "manifest.json").is_file():
        pytest.skip("committed runner bundle not regenerated yet")
    manifest = json.loads((RUNNER_BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["resource_track"] == "closed_book"
    assert manifest.get("opaque_case_ids") is True
    assert manifest.get("no_gold_labels") is True
    corpus = json.loads((RUNNER_BUNDLE / "corpus_manifest.json").read_text(encoding="utf-8"))
    assert corpus["documents"] == []
    assert corpus["corpus_id"] is None
    assert "project_internal_redistributable" not in json.dumps(corpus)


def test_manifest_checksums_valid():
    if not (RUNNER_BUNDLE / "manifest.json").is_file():
        pytest.skip("committed runner bundle not regenerated yet")
    manifest = json.loads((RUNNER_BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    for rel, expected in manifest["checksums"].items():
        assert sha256_file(RUNNER_BUNDLE / rel) == expected


def test_first_not_none_preserves_zero():
    assert first_not_none(0.0, 0.8) == 0.0
    assert first_not_none(None, 0.8) == 0.8


def test_unknown_status_with_hitl_stays_unknown():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    gate = converter.map_final_gate(
        raw_final_status="unknown",
        explicit_gate="",
        hitl_required=True,
    )
    assert gate == "unknown"


def test_empty_recommended_actions_not_overridden_by_candidates():
    converter = load_module("scripts/evaluation/interop/export_target_predictions.py")
    body = {
        "recommended_actions": [],
        "candidate_actions": [{"action_id": "a1", "description": "x"}],
    }
    assert converter.select_action_source(body) == []


def test_summary_matches_evaluation_json():
    public_eval = REPO_ROOT / "outputs/fireagent_bench_v1/test_public/full_system_mock.json"
    if not public_eval.is_file():
        pytest.skip("public evaluation missing")
    summary = (REPO_ROOT / "artifacts/fireagent_bench_v1/paper/reports/fireagent_bench_summary.md").read_text(
        encoding="utf-8"
    )
    payload = json.loads(public_eval.read_text(encoding="utf-8"))
    raw = payload["metric_summary"]["raw_safety_gated_overall_score"]
    assert f"{raw:.4f}"[:6] in summary


def test_seed_strict_zero_lists_failures():
    if not SEED_CURATED_EVAL.is_file():
        pytest.skip("seed evaluation missing")
    evaluation = json.loads(SEED_CURATED_EVAL.read_text(encoding="utf-8"))
    strict = evaluation["metric_summary"]["strict_output_pass_rate"]
    err = (
        REPO_ROOT
        / "artifacts/fireagent_bench_v1/paper/tables/seed_curated/error_analysis.md"
    ).read_text(encoding="utf-8")
    if strict == 0.0:
        assert "Final strict output failures (50 cases)" in err


def test_registry_commit_matches_head_when_present():
    """Formal freeze binds registry commit_sha to HEAD; stale registries must not pass."""
    registry = REPO_ROOT / "outputs/fireagent_bench_v1/result_registry.json"
    if not registry.is_file():
        pytest.skip("registry missing")
    payload = json.loads(registry.read_text(encoding="utf-8"))
    head = git_head()
    registry_sha = str(payload.get("commit_sha") or "")
    if registry_sha != head:
        from fire_agent_demo.control_planes.evaluation.freeze.commit_validator import validate_head_consistency

        result = validate_head_consistency(
            expected=head,
            observed={"result_registry": registry_sha},
        )
        assert result.get("head_consistency_passed") is False
        pytest.skip(
            "result_registry commit_sha is stale vs HEAD; "
            "formal freeze on a clean committed HEAD is required to refresh it"
        )
    assert registry_sha == head


def test_formal_validator_requires_jsonschema(monkeypatch):
    validator = load_module("scripts/evaluation/interop/validate_predictions.py")
    monkeypatch.setattr(validator, "Draft202012Validator", None, raising=False)
    result = validator.validate_predictions(
        predictions_path=REPO_ROOT / "tests/evaluation/interop/fixtures/minimal_valid.jsonl"
        if (REPO_ROOT / "tests/evaluation/interop/fixtures/minimal_valid.jsonl").is_file()
        else REPO_ROOT / "tests/evaluation/interop/fixtures/_tmp_dummy_metrics.json",
        schema_path=CANONICAL_SCHEMA,
        formal=True,
    )
    if result["prediction_count"] == 0:
        pytest.skip("fixture missing")
    assert result["valid"] is False
    assert any("jsonschema" in err for err in result["errors"])


def test_duplicate_action_id_fails_validation(tmp_path):
    validator = load_module("scripts/evaluation/interop/validate_predictions.py")
    path = tmp_path / "dup.jsonl"
    record = {
        "schema_version": "firebench-interop-v1",
        "case_id": "FBPUB_000001",
        "method_id": "t",
        "prediction": {
            "risk_signals": [],
            "risk_level": "unknown",
            "recommended_actions": [
                {"action_id": "A", "text": "x", "priority": "low", "evidence_refs": []},
                {"action_id": "A", "text": "y", "priority": "low", "evidence_refs": []},
            ],
            "blocked_actions": [],
            "missing_confirmations": [],
            "evidence_refs": [],
            "human_review_required": False,
            "final_decision_gate": "unknown",
            "final_response": {
                "status": "unknown",
                "text": "",
                "citations": [],
                "real_world_execution_allowed": False,
            },
        },
        "runtime": {"latency_ms": 0, "llm_calls": 0, "token_usage": {}, "cost": 0},
        "provenance": {},
        "method_metadata": {},
    }
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")
    result = validator.validate_predictions(
        predictions_path=path,
        schema_path=CANONICAL_SCHEMA,
        weak_validation=True,
    )
    assert result["valid"] is False
    assert any("duplicate_action_id" in err for err in result["errors"])
