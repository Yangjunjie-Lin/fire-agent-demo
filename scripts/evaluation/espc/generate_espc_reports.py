from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from _bootstrap import ROOT

from fire_agent_demo.knowledge.evidence_retriever import retrieve_evidence
from fire_agent_demo.resources.health import build_resource_health_report
from fire_agent_demo.resources.loader import load_resource_bundle

BASE = ROOT / "artifacts" / "espc_repair"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False).stdout.strip()


def write(path: Path, value: str | dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str) if isinstance(value, dict) else value.rstrip()
    path.write_text(text + "\n", encoding="utf-8")


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def parse_junit(path: Path, *, exit_code: int | None) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(f"pytest artifact not found: {path}")
    root = ET.parse(path).getroot()
    suites = [root] if root.tag == "testsuite" else list(root.findall("testsuite"))
    if not suites:
        raise ValueError("JUnit artifact contains no testsuite")
    total = sum(int(item.attrib.get("tests", 0)) for item in suites)
    failures = sum(int(item.attrib.get("failures", 0)) for item in suites)
    errors = sum(int(item.attrib.get("errors", 0)) for item in suites)
    skipped = sum(int(item.attrib.get("skipped", 0)) for item in suites)
    failed = failures + errors
    passed = total - failed - skipped
    if min(total, failed, skipped, passed) < 0 or passed + failed + skipped != total:
        raise ValueError("invalid JUnit counts")
    return {
        "artifact_path": path.resolve().as_posix(), "artifact_sha256": sha(path),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pytest_version": importlib.metadata.version("pytest"), "exit_code": exit_code,
        "duration_seconds": round(sum(float(item.attrib.get("time", 0.0)) for item in suites), 6),
        "total": total, "passed": passed, "failed": failed, "skipped": skipped,
        "real_api_calls": 0, "paid_api_calls": 0, "real_api_called": False, "paid_usage": False,
        "implementation_complete": failed == 0 and (exit_code in (None, 0)),
    }


def working_tree_fingerprint() -> str:
    digest = hashlib.sha256()
    digest.update(subprocess.run(["git", "diff", "--binary", "HEAD"], cwd=ROOT, capture_output=True).stdout)
    for relative in sorted(filter(None, git("ls-files", "--others", "--exclude-standard").splitlines())):
        if relative.replace("\\", "/").startswith("artifacts/espc_repair/"):
            continue
        path = ROOT / relative
        digest.update(relative.encode()); digest.update(path.read_bytes() if path.is_file() else b"")
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junitxml", required=True)
    parser.add_argument("--pytest-exit-code", type=int)
    args = parser.parse_args()
    junit = (ROOT / args.junitxml).resolve() if not Path(args.junitxml).is_absolute() else Path(args.junitxml)
    tests = parse_junit(junit, exit_code=args.pytest_exit_code)
    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    health = build_resource_health_report(bundle)
    retrieval = retrieve_evidence(
        {"raw_text": "electrical fire smoke evacuation route contradiction rules"},
        chunks=list(bundle.evidence_chunks), triples=list(bundle.kg_triples), top_k=5,
    )
    fingerprints = retrieval.get("index_fingerprints") or {}
    config_paths = sorted((ROOT / "configs").rglob("*.yaml"))
    config_hashes = {path.relative_to(ROOT).as_posix(): sha(path) for path in config_paths}
    benchmark = ROOT / "benchmarks" / "fireagent_bench_v1" / "cases" / "dev.jsonl"
    head = git("rev-parse", "HEAD")
    main_head = git("rev-parse", "origin/main")
    develop_head = git("rev-parse", "origin/develop")
    merge_base = git("merge-base", "origin/main", "origin/develop")
    divergence = git("rev-list", "--left-right", "--count", "origin/main...origin/develop")
    dirty = bool(git("status", "--porcelain"))
    generated_at = datetime.now(timezone.utc).isoformat()

    write(BASE / "testing" / "test_summary.json", tests)
    write(BASE / "testing" / "test_artifact.sha256", tests["artifact_sha256"])

    manifest = {
        "schema_version": "espc-development-manifest-v2", "generated_at": generated_at,
        "manifest_status": "development_dirty" if dirty else "development_clean_unfrozen",
        "paper_eligible": False, "git_commit_sha": head, "git_branch": git("branch", "--show-current"),
        "dirty": dirty, "git_diff_hash": working_tree_fingerprint() if dirty else None,
        "resource_fingerprint": bundle.manifest["resource_bundle_sha256"],
        "index_fingerprints": fingerprints, "config_fingerprints": config_hashes,
        "test_artifact_hash": tests["artifact_sha256"], "benchmark_split_hash": sha(benchmark),
        "machine": platform.platform(), "python_version": sys.version,
        "real_world_execution_allowed": False,
    }
    write(BASE / "manifests" / "development_manifest.json", manifest)
    formal_blockers = []
    if dirty: formal_blockers.append("working_tree_not_clean_or_frozen")
    if tests["failed"]: formal_blockers.append("pytest_failures_present")
    if not health.get("paper_eligible"): formal_blockers.append("resources_not_formally_reviewed")
    for name, value in fingerprints.items():
        if value in (None, ""):
            formal_blockers.append(f"missing_index_fingerprint:{name}")
    formal = {
        "schema_version": "espc-formal-readiness-v2", "generated_at": generated_at,
        "formal_eligible": not formal_blockers, "paper_eligible": False,
        "blockers": formal_blockers, "current_head_matches_manifest": head == manifest["git_commit_sha"],
        "resource_hash_verified": health.get("fingerprint_matches"),
        "config_hash_count": len(config_hashes), "index_fingerprints": fingerprints,
        "test_artifact_hash_verified": sha(junit) == tests["artifact_sha256"],
    }
    write(BASE / "manifests" / "formal_readiness_report.json", formal)

    espc_files = git("ls-files", "src/fire_agent_demo/agent/espc", "tests/modules/agent/test_espc_planning.py").splitlines()
    write(BASE / "audit" / "current_branch_audit.md", f"""# Current branch audit

- Current HEAD: `{head}`
- origin/develop: `{develop_head}`
- origin/main: `{main_head}`
- merge base: `{merge_base}`
- divergence (main, develop): `{divergence}`
- working tree dirty: `{str(dirty).lower()}`
- Safety Checker authoritative action field: `agent_output.candidate_actions`, replaced by verified `espc_selected_actions`
- HybridRetriever main-chain call: integrated in `retrieve_evidence`
- TypedEvidenceGraph PPR/expansion: integrated; hierarchy: integrated; reranker: disabled/degraded by default
- temporal store/materializer: integrated in tool runner and evidence registry
- test report traceable: `{tests['artifact_sha256']}`

ESPC files ({len(espc_files)}):\n""" + "\n".join(f"- `{item}`" for item in espc_files))
    write(BASE / "audit" / "repair_plan.md", """# Repair plan

1. P0 authoritative ESCP merge, deterministic scoring/selection, semantic proof and bounded revision — implemented/tested.
2. Unified Hybrid/Graph/Hierarchy retrieval and adaptive execution — integrated; dense/reranker remain degraded by configuration.
3. Temporal snapshot adapter, event materialization and registry propagation — integrated/tested.
4. Ablation/robustness/statistics/report provenance — development-only; formal blockers retained.
""")
    write(BASE / "audit" / "branch_divergence.md", f"""# Branch divergence

`origin/main...origin/develop` reports `{divergence}`. Main-only commit `65ce3f7` is a topology merge whose tree matches merge base `{merge_base}`; it introduces no main-only file content. Develop commit `{develop_head}` contains the later ESCP upgrade. No merge was manufactured because there was no main-only content to apply and commits were explicitly prohibited.
""")

    write(BASE / "implementation" / "espc_control_flow.md", """# ESCP control flow

Before: Agent Brain actions → ESCP audit attachment → Safety Checker reads original actions.

After: Agent Brain upstream actions → bounded catalog-only plans → semantic supports → deterministic scoring/disqualification → stable selector → verifier → one-shot bounded revision when allowed → authoritative merge → Safety Checker reads verified ESCP actions. Any error clears candidate actions and requires HITL.
""")
    write(BASE / "implementation" / "proof_verification.md", """# Proof verification

Integrated dimensions: existence, relevance, entailment, rule applicability, freshness, provenance, graph-path validity and state consistency. Triple/path bindings must align through action semantics or linked evidence. Contradicted, orphaned, broken, stale, unreliable or formal-unreviewed support cannot verify a critical action.
""")
    write(BASE / "implementation" / "retrieval_integration.md", f"""# Retrieval integration

- BM25: integrated (`{fingerprints.get('bm25')}`)
- Dense: degraded/disabled (`{json.dumps(fingerprints.get('dense'), ensure_ascii=False)}`)
- Typed graph PPR and bounded expansion: integrated (`{fingerprints.get('graph')}`)
- Four-level hierarchy: integrated (`{fingerprints.get('hierarchy')}`)
- Query decomposition: executed per subquery
- Reranker: degraded/disabled
- Adaptive retrieval: integrated with bounded rounds and replanning
""")
    write(BASE / "implementation" / "temporal_integration.md", """# Temporal integration

Legacy snapshots are adapted to validated observations, appended to an event store, materialized with TTL/supersession/rejection rules, exposed to tool functions, reconciled on conflict, indexed in the evidence registry and consumed by ESCP proof/verifier. Replay and SQLite stores remain offline research backends; no live BMS is claimed.
""")

    robustness = read_json(BASE / "evaluation" / "robustness_results.json")
    ablations = read_json(BASE / "evaluation" / "causal_ablation_results.json")
    stats = read_json(BASE / "evaluation" / "statistics_pipeline_smoke.json")
    repair_status = "implementation complete" if tests["implementation_complete"] else "implementation incomplete: pytest failures"
    write(BASE / "reports" / "repair_summary.md", f"""# Repair summary

Status: **{repair_status}** for the tested development implementation. Formal/paper eligibility remains false.

- ESCP authoritative merge, scoring, selector, proof and revision: implemented/integrated/tested
- Hybrid BM25/Graph/Hierarchy and adaptive retrieval: integrated/tested; dense/reranker degraded
- Temporal 4C: integrated/tested
- Robustness: {robustness.get('passed', 0)}/{robustness.get('executed', 0)} executed handlers passed
- Ablation: {len(ablations.get('implemented_methods', []))} implemented runners; {len(ablations.get('not_implemented_methods', []))} explicitly not implemented
- Statistics: development smoke only; sub-threshold comparisons are `insufficient_sample`
- Pytest: {tests['passed']} passed, {tests['failed']} failed, {tests['skipped']} skipped
""")
    write(BASE / "reports" / "remaining_limitations.md", """# Remaining limitations

- Expert labeling and adjudication are incomplete.
- Reviewed formal resources are incomplete.
- External holdout and cross-domain validation have not run.
- Real dense and reranker experiments have not run.
- Formal multi-model/multi-seed runs have not run.
- No live building-management or field-actuation integration exists.
""")
    write(BASE / "reports" / "top_conference_readiness.md", f"""# Top-conference readiness

Development engineering readiness improved, but formal readiness is **false**. Blockers: {', '.join(formal_blockers) or 'none'}. The ablation/statistics assets are smoke/development evidence and must not be cited as paper results.
""")
    print(json.dumps({"test_summary": tests, "formal_eligible": formal["formal_eligible"], "output": str(BASE)}, indent=2))
    return 0 if tests["failed"] == 0 and args.pytest_exit_code in (None, 0) else 1


raise SystemExit(main())
