"""Structure contracts for FireAgent-Bench v1 layout refactor."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from fire_agent_demo.evaluation.fireagent_bench.core.artifact_paths import (
    ANNOTATION_GUIDELINES,
    ANNOTATION_PROTOCOL,
    CASE_SCHEMA,
    CHALLENGE_CASE_COUNT,
    CHALLENGE_CASES,
    DEV_CASE_COUNT,
    DEV_CASES,
    LEGACY_INTERNAL_AGGREGATE_CASE_COUNT,
    LEGACY_INTERNAL_AGGREGATE_CASES,
    METRIC_RESULT_SCHEMA,
    PREDICTION_SCHEMA,
    REPO_ROOT,
    SCHEMA_ROOT,
    SEED_CURATED_CASE_COUNT,
    SEED_CURATED_CASES,
    TEST_PUBLIC_CASE_COUNT,
    TEST_PUBLIC_CASES,
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _nonempty_lines(path: Path) -> int:
    return sum(1 for line in path.read_text(encoding="utf-8").splitlines() if line.strip())


def test_tests_dir_has_no_canonical_data_dirs():
    bench_tests = REPO_ROOT / "tests" / "evaluation" / "fireagent_bench"
    for name in ("cases", "results", "reports", "schemas", "converters"):
        assert not (bench_tests / name).exists(), f"canonical dir must not live under tests: {name}"


def test_path_registry_fixed_assets_exist():
    for path in (
        DEV_CASES,
        TEST_PUBLIC_CASES,
        CHALLENGE_CASES,
        SEED_CURATED_CASES,
        LEGACY_INTERNAL_AGGREGATE_CASES,
        CASE_SCHEMA,
        PREDICTION_SCHEMA,
        METRIC_RESULT_SCHEMA,
        ANNOTATION_GUIDELINES,
        ANNOTATION_PROTOCOL,
    ):
        assert path.is_file(), f"missing fixed asset: {path}"


def test_single_canonical_schema_source():
    assert SCHEMA_ROOT.is_dir()
    schemas = sorted(p.name for p in SCHEMA_ROOT.glob("*.json"))
    assert schemas == [
        "case.schema.json",
        "metric_result.schema.json",
        "prediction.schema.json",
    ]
    legacy = REPO_ROOT / "tests" / "evaluation" / "fireagent_bench" / "schemas"
    assert not legacy.exists()


def test_case_counts():
    assert _nonempty_lines(DEV_CASES) == DEV_CASE_COUNT
    assert _nonempty_lines(TEST_PUBLIC_CASES) == TEST_PUBLIC_CASE_COUNT
    assert _nonempty_lines(CHALLENGE_CASES) == CHALLENGE_CASE_COUNT
    assert _nonempty_lines(SEED_CURATED_CASES) == SEED_CURATED_CASE_COUNT
    assert _nonempty_lines(LEGACY_INTERNAL_AGGREGATE_CASES) == (
        LEGACY_INTERNAL_AGGREGATE_CASE_COUNT
    )


def test_case_sha256_matches_pre_refactor_baseline():
    expected = {
        DEV_CASES: "fbb7d85c16a0e827dfe2be7de45e802191108c90a077718380134c84b323a351",
        TEST_PUBLIC_CASES: "c5f7ad2102b42ad4a9bac86d8710d6159e0580cda0da2dc21011abfb9a3c97f4",
        CHALLENGE_CASES: "b1edab4c512eceee5c422dd95605726389d297c067de0845c511a1330e4f6b3f",
        SEED_CURATED_CASES: "304e9480ae01c87f90f93aaa51610d7f5d71db83e507f42ddcff152f2c9cc6be",
        LEGACY_INTERNAL_AGGREGATE_CASES: (
            "0df1cf8b638e4d3c037500b36dd822898c9c400d70af61992643bffb9e774567"
        ),
    }
    for path, digest in expected.items():
        assert _sha256(path) == digest, f"SHA256 drift for {path}"


def test_no_old_path_hardcoding_in_production_code():
    roots = [REPO_ROOT / "src", REPO_ROOT / "scripts", REPO_ROOT / "configs"]
    forbidden = (
        "tests/evaluation/fireagent_bench/cases",
        "tests/evaluation/fireagent_bench/results",
        "tests/evaluation/fireagent_bench/reports",
        "tests/evaluation/fireagent_bench/schemas",
        "fireagent_bench_external_holdout",
    )
    offenders: list[str] = []
    for root in roots:
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if path.suffix.lower() not in {".py", ".md", ".yml", ".yaml", ".json", ".toml"}:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for token in forbidden:
                if token in text:
                    offenders.append(f"{path.relative_to(REPO_ROOT)}:{token}")
    assert not offenders, "old paths remain in production code:\n" + "\n".join(offenders)


def test_interop_runner_bundle_has_no_gold():
    runner_manifest = (
        REPO_ROOT / "artifacts" / "firebench_interop_v1" / "runner_seed_curated" / "manifest.json"
    )
    if not runner_manifest.is_file():
        pytest.skip("interop runner bundle not exported yet")
    manifest = json.loads(runner_manifest.read_text(encoding="utf-8"))
    assert manifest.get("no_gold_labels") is True
    input_cases = runner_manifest.parent / "input_cases.jsonl"
    assert input_cases.is_file()
    for line in input_cases.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        flat = json.dumps(row)
        assert "expected_" not in flat
        assert "gold_labels" not in row
