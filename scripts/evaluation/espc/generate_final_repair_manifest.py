from __future__ import annotations

import argparse
import hashlib
import json
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.agent.espc.retrieval_levels import execute_retrieval_level
from fire_agent_demo.evaluation.espc.methods import CAUSAL_ABLATIONS, IMPLEMENTED_CAUSAL_RUNNERS
from fire_agent_demo.resources.loader import load_resource_bundle


BASE = ROOT / "artifacts/espc_final_repair"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()


def write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", default="artifacts/espc_final_repair/testing/junit.xml")
    parser.add_argument("--exit-code", type=int, required=True)
    args = parser.parse_args()
    junit = ROOT / args.junit
    if not junit.is_file():
        raise SystemExit("JUnit artifact missing")
    tree = ET.parse(junit)
    suite = tree.getroot().find("testsuite") if tree.getroot().tag == "testsuites" else tree.getroot()
    if suite is None:
        raise SystemExit("JUnit testsuite missing")
    properties = {item.get("name"): item.get("value") for item in suite.findall("./properties/property")}
    head = git("rev-parse", "HEAD")
    if properties.get("git_commit_sha") != head:
        raise SystemExit("JUnit commit SHA does not match current HEAD")
    total = int(suite.get("tests") or 0)
    failed = int(suite.get("failures") or 0) + int(suite.get("errors") or 0)
    skipped = int(suite.get("skipped") or 0)
    junit_hash = sha(junit)
    summary = {
        "artifact_path": junit.relative_to(ROOT).as_posix(), "artifact_sha256": junit_hash,
        "git_commit_sha": head, "git_branch": git("branch", "--show-current"),
        "generated_at": datetime.now(timezone.utc).isoformat(), "pytest_version": pytest_version(),
        "total": total, "passed": total - failed - skipped, "failed": failed, "skipped": skipped,
        "duration_seconds": float(suite.get("time") or 0.0), "exit_code": args.exit_code,
        "paid_api_calls": 0, "real_api_calls": 0, "real_world_execution_allowed": False,
    }
    write(BASE / "testing/test_summary.json", summary)
    (BASE / "testing/test_artifact.sha256").write_text(f"{junit_hash}  junit.xml\n", encoding="utf-8")

    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    incident = {"scenario": "electrical fire smoke power isolation"}
    production = execute_retrieval_level("R2", incident, [], [], bundle, {"dense_provider": "disabled", "reranker_provider": "disabled"}, {})
    mock = execute_retrieval_level("R2", incident, [], [], bundle, {"dense_provider": "mock", "reranker_provider": "mock", "provider_seed": 20260716}, {})
    graph = execute_retrieval_level("R3", incident, [], [], bundle, {}, {})
    dirty = bool(git("status", "--porcelain"))
    config_paths = sorted(path for path in (ROOT / "configs").rglob("*.yaml") if path.is_file())
    benchmark = ROOT / "benchmarks/fireagent_bench_v1/cases/dev.jsonl"
    manifest = {
        "schema_version": "espc-final-repair-development-manifest-v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "git_commit_sha": head, "git_branch": git("branch", "--show-current"),
        "origin_develop_sha": git("rev-parse", "origin/develop"), "origin_main_sha": git("rev-parse", "origin/main"),
        "dirty": dirty, "clean": not dirty,
        "manifest_status": "development_dirty" if dirty else "development_clean",
        "formal_eligibility": False,
        "formal_ineligibility_reasons": (["dirty_worktree"] if dirty else []) + ["resources_not_formally_reviewed", "no_external_holdout", "no_expert_adjudication", "no_real_model_dense_reranker_experiment"],
        "resource_fingerprint": bundle.manifest["resource_bundle_sha256"],
        "benchmark_split_path": benchmark.relative_to(ROOT).as_posix(), "benchmark_split_hash": sha(benchmark),
        "config_fingerprints": {path.relative_to(ROOT).as_posix(): sha(path) for path in config_paths},
        "index_fingerprints": {
            "production": {
                "bm25": production["index_fingerprints"].get("bm25"),
                "dense": {"status": "disabled", "provider": "disabled", "reason": "production_default_disabled"},
                "reranker": {"status": "disabled", "provider": "disabled", "reason": "production_default_disabled"},
            },
            "offline_mock_test": {
                "hybrid": mock["index_fingerprints"].get("hybrid"), "dense": mock["index_fingerprints"].get("dense"),
                "reranker": {"status": "enabled", "provider": "mock", "rank_trace": mock["retrieval_results"].get("reranker_trace")},
                "graph": graph["index_fingerprints"].get("graph"), "hierarchy": graph["index_fingerprints"].get("hierarchy"),
            },
        },
        "seed": {"deterministic": True, "experiment_seed": None, "seed_status": "not_applicable"},
        "test_artifact_hash": junit_hash, "test_exit_code": args.exit_code,
        "machine": platform.platform(), "python_version": sys.version,
        "paid_api_calls": 0, "real_world_execution_allowed": False, "paper_eligible": False,
    }
    write(BASE / "manifests/development_manifest.json", manifest)
    write(BASE / "manifests/formal_readiness_report.json", {
        "schema_version": "espc-final-repair-formal-readiness-v1", "git_commit_sha": head,
        "eligible": False, "status": "not_formally_eligible", "development_manifest_status": manifest["manifest_status"],
        "blockers": manifest["formal_ineligibility_reasons"], "test_exit_code": args.exit_code,
        "real_world_execution_allowed": False,
    })
    write(BASE / "evaluation/implemented_ablations.json", {
        "method_status": "implemented", "methods": sorted(IMPLEMENTED_CAUSAL_RUNNERS),
        "implemented_count": len(IMPLEMENTED_CAUSAL_RUNNERS),
        "smoke_execution_report": "causal_ablation_smoke.json",
        "switch_validation_required": True, "paper_eligible": False,
    })
    not_implemented = sorted(set(CAUSAL_ABLATIONS) - set(IMPLEMENTED_CAUSAL_RUNNERS))
    write(BASE / "evaluation/unimplemented_ablations.json", {
        "method_status": "not_implemented", "methods": not_implemented,
        "not_implemented_count": len(not_implemented), "excluded_from_means": True,
    })
    print(json.dumps({"head": head, "dirty": dirty, "junit_sha256": junit_hash, "total": total, "failed": failed}, indent=2))
    return 0


def pytest_version() -> str:
    try:
        import pytest
        return str(pytest.__version__)
    except Exception:
        return "unknown"


raise SystemExit(main())
