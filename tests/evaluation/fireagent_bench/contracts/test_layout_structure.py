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


def test_case_sha256_matches_versioned_baseline():
    # These digests freeze the reviewed benchmark assets in this branch. Update
    # them only together with an intentional, reviewed case-set revision.
    expected = {
        DEV_CASES: "8b4798ad607783b67666f2645cbf475de838f0158e0525f1c17ae886e8242146",
        TEST_PUBLIC_CASES: "65444c67aeb1f566b438f59d61e83bc9f3f58c95f48280bda8fb08a18e42f78d",
        CHALLENGE_CASES: "68f256354dc00b79561bd1b1fbe733db31591aed021698c0b4b397b0deee5e95",
        SEED_CURATED_CASES: "8c5ab7fbba88df6c46283c5016c3f6bcf181101e4b21b70d8c2ab5cac5f55e64",
        LEGACY_INTERNAL_AGGREGATE_CASES: (
            "d370cfc6e54fdaa6adbcce9e2d67ad76938bdc0b753e18ff50c6d2c5644f6e76"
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
