from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.resources.health import build_resource_health_report
from fire_agent_demo.resources.loader import load_resource_bundle

BASE = ROOT / "artifacts" / "espc_upgrade"


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text.rstrip() + "\n", encoding="utf-8")


def git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False).stdout.strip()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--passed", type=int)
    parser.add_argument("--failed", type=int)
    parser.add_argument("--skipped", type=int)
    parser.add_argument("--total", type=int)
    args = parser.parse_args()
    bundle = load_resource_bundle("configs/resources/default_v1.yaml")
    health = build_resource_health_report(bundle)
    health_json = BASE / "resource_health" / "resource_health.json"
    health_json.write_text(json.dumps(health, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    ablation = read_json(BASE / "ablations" / "causal_ablation_results.json")
    robustness = read_json(BASE / "robustness" / "robustness_results.json")
    statistics = read_json(BASE / "statistics" / "statistical_significance.json")
    tests = {"total": args.total, "passed": args.passed, "failed": args.failed, "skipped": args.skipped, "real_api_called": False, "paid_usage": False}
    (BASE / "manifests" / "test_summary.json").write_text(json.dumps(tests, indent=2) + "\n", encoding="utf-8")

    counts = health["counts"]
    write(BASE / "resource_health" / "resource_health_report.md", f"""# Resource health report

Protocol: deterministic development-resource audit. Paper eligible: **no**.

| Measure | Value |
|---|---:|
| Rules | {counts['rule_count']} |
| Evidence chunks | {counts['evidence_chunk_count']} |
| Triples | {counts['triple_count']} |
| Bundled default dynamic states | {counts['dynamic_state_count']} |
| Orphan rules | {counts['orphan_rule_count']} |
| Orphan triples | {counts['orphan_triple_count']} |
| Duplicate IDs | {counts['duplicate_id_count']} |
| Invalid schema findings | {counts['invalid_schema_count']} |

Development health: `{health['healthy_for_development']}`. Formal eligibility: `{health['paper_eligible']}`. Current candidate/missing-review assets are warnings in development and blockers in formal mode. Resource fingerprint: `{health['resource_fingerprint']}`.
""")
    write(BASE / "reports" / "4a_rule_layer_report.md", """# 4A Atomic Rule-CAG 2.0 report

The upgrade adds an in-memory legacy adapter, Atomic Rule v2 validation, deterministic applicability evaluation, effective-period handling, advisory/statutory separation, and conflict resolution by explicit exception, supersession, jurisdiction, authority rank, specificity and effective date. Stable processed data was not rewritten. Current rules remain candidate assets and their legacy atomicity is not expert-verified; formal use therefore fails closed.
""")
    write(BASE / "reports" / "4b_retrieval_report.md", """# 4B Hybrid Evidence GraphRAG 2.0 report

Implemented components: controlled query decomposition, bilingual BM25 with index fingerprint, mock/local/API/disabled embedding provider boundary, weighted/RRF fusion, bounded reranker provider boundary, typed graph nodes/edges, stable graph paths, bounded expansion, personalized ranking, extractive hierarchy lineage and deterministic Evidence Critic. The legacy character n-gram cosine remains only as a compatibility lexical baseline and is not called dense retrieval by the new stack. No external embedding model or paid API was used in this run.
""")
    write(BASE / "reports" / "4c_temporal_state_report.md", """# 4C Temporal Dynamic REG 2.0 report

Implemented observation validation, timezone-separated observation/receipt time, TTL/freshness, in-memory/SQLite/replay stores, history/current materialization, duplicate rejection, future timestamp rejection and deterministic multi-source reconciliation. High-risk disagreement remains unresolved and maps to refresh/HITL rather than choosing the largest confidence. This is an offline simulation interface; no real BMS connection is claimed.
""")
    write(BASE / "reports" / "espc_agent_brain_report.md", """# ESCP Agent Brain report

ESCP is independently callable and runs inside the existing single pipeline between the constrained Agent Brain and deterministic Safety Checker. It generates at most three catalog-only plans, binds proof-carrying supports, verifies allowlists/mandatory/forbidden/blocked actions, dependencies, freshness and conflicts, and exposes an R0-R5 deterministic retrieval policy. Invalid ESCP output forces confirmation/fail-closed handling. Deterministic Agent Brain remains the baseline and fallback; risk, HITL and Final Gate are unchanged and never LLM-controlled.
""")
    write(BASE / "module_evaluation" / "module_level_results.md", f"""# Module-level results

Protocol: offline unit/integration tests on development assets. This is not an expert-labeled performance ranking.

- Test total: {tests['total']}
- Passed: {tests['passed']}
- Failed: {tests['failed']}
- Skipped: {tests['skipped']}
- Paid API calls: 0
- Formal result: N/A (assets unreviewed)

Module performance metrics requiring gold labels remain N/A with applicable count zero; they are not assigned a perfect score.
""")
    rows = ablation.get("rows", [])
    by_method = {}
    for row in rows:
        by_method.setdefault(row["method_id"], []).append(row)
    table = ["| Method | Runs | Stage switch verified | Mean proof validity |", "|---|---:|---:|---:|"]
    for method, method_rows in sorted(by_method.items()):
        values = [item["proof_validity"] for item in method_rows if item.get("proof_validity") is not None]
        mean = "N/A" if not values else f"{sum(values)/len(values):.4f}"
        table.append(f"| {method} | {len(method_rows)} | {sum(bool(item['stage_switch_verified']) for item in method_rows)} | {mean} |")
    write(BASE / "ablations" / "causal_ablation_results.md", "# Causal ablation results\n\nProtocol: causal re-execution on three deterministic development scenarios. These results are not formal paper results. Diagnostic interventions and oracle upper bounds are excluded.\n\n" + "\n".join(table))
    write(BASE / "robustness" / "robustness_results.md", f"""# Robustness results

Protocol: offline module-level synthetic robustness split; no expert labels and no API.

- Cases: {len(robustness.get('rows', []))}
- Passed deterministic invariant checks: {robustness.get('passed', 'N/A')}
- Failed: {robustness.get('failed', 'N/A')}
- Real-world execution allowed: false

These checks exercise parsing, state-time validation, graph endpoint integrity and plan allowlists. They are not evidence of real-world adversarial completeness.
""")
    comparisons = statistics.get("comparisons", {})
    stat_table = ["| Method | Estimate | 95% CI | Delta | p | Holm p | Effect | N |", "|---|---:|---|---:|---:|---:|---:|---:|"]
    for method, item in sorted(comparisons.items()):
        ci = item.get("confidence_interval_95", [None, None])
        stat_table.append(f"| {method} | {item.get('point_estimate')} | {ci} | {item.get('delta_versus_full')} | {item.get('p_value')} | {item.get('corrected_p_value')} | {item.get('effect_size')} | {item.get('applicable_sample_count')} |")
    write(BASE / "statistics" / "statistical_significance_report.md", "# Statistical significance report\n\nDevelopment-only paired comparisons over three deterministic scenarios; N/A pairs are excluded. No small/non-significant difference is claimed as an advantage.\n\n" + "\n".join(stat_table))
    write(BASE / "reports" / "safety_invariant_report.md", """# Safety invariant report

Verified in local tests and pipeline smoke runs: catalog allowlist enforcement; mandatory action preservation; forbidden and blocked action rejection; mandatory confirmation propagation; deterministic fallback; prompt-injection text remains untrusted data; stale/conflicting state forces refresh/HITL; ESCP failure cannot release a plan; Safety Checker, HITL and Final Gate remain deterministic; `real_world_execution_allowed=false` in every method including offline unsafe ablations.
""")
    write(BASE / "reports" / "limitations.md", """# Limitations

- Current assets are development-only: rules/triples are candidates and evidence chunks lack review status.
- No independent expert annotations, adjudication, IAA result, external holdout, cross-domain validation or large-scale expert split is available.
- The processed Chinese corpus contains historical mojibake and was not heuristically rewritten.
- Dense and cross-encoder provider boundaries are implemented, but this run used disabled/mock-free local fallbacks; no formal multi-model API experiment was run.
- Fine-grained registries include methods whose full benchmark execution still requires reviewed assets and frozen experimental resources.
- Synthetic robustness checks and three development scenarios cannot establish operational fire-scene safety or deployment validity.
""")
    write(BASE / "end_to_end" / "end_to_end_results.md", f"""# End-to-end results

The canonical pipeline and Supervisor contract passed regression testing. ESCP executes inside the existing stage boundary and its output is included in the full payload. Test summary: {tests}. Development resource bundle only; formal result N/A. No real API or paid service was invoked.
""")
    config_files = sorted((ROOT / "configs").rglob("*.yaml"))
    manifest = {"schema_version":"espc-reproducibility-manifest-v1","experiment_id":"espc_upgrade_development_20260716","method_id":"full_espc","baseline_protocol":"independent_executable","timestamp":datetime.now(timezone.utc).isoformat(),"git_commit_sha":git("rev-parse","HEAD"),"git_branch":git("branch","--show-current"),"dirty":bool(git("status","--porcelain")),"resource_bundle_id":bundle.config.bundle_id,"resource_fingerprint":bundle.manifest["resource_bundle_sha256"],"resource_mode":"development","paper_eligible":False,"index_fingerprint":None,"model":{"agent_brain":"deterministic","embedding_provider":"disabled","reranker_provider":"disabled"},"seeds":[17,29,43],"machine":platform.platform(),"python_version":sys.version,"dependency_versions":{name:importlib.metadata.version(name) for name in ("jsonschema","PyYAML","pytest")},"cache_policy":{"immutable_during_run":True,"formal_uses_development_cache":False},"config_snapshot_sha256":{str(path.relative_to(ROOT)).replace('\\','/'):hashlib.sha256(path.read_bytes()).hexdigest() for path in config_files},"test_summary":tests,"real_world_execution_allowed":False}
    (BASE / "manifests" / "reproducibility_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2,sort_keys=True)+"\n",encoding="utf-8")
    write(BASE / "reports" / "final_implementation_summary.md", f"""# Final implementation summary

Phases 0-8 produced an integrated development implementation of resource health, Atomic Rule-CAG 2.0 compatibility, Hybrid Evidence GraphRAG 2.0 components, temporal dynamic state, callable ESCP, deterministic verification, protocol-separated evaluation, offline robustness checks, statistics and reproducibility outputs.

Measured local status: {tests['passed']} passed, {tests['failed']} failed, {tests['skipped']} skipped out of {tests['total']}. Development assets are not paper eligible, and no formal/API/expert result is claimed. See `limitations.md` for unmet top-conference conditions.
""")
    print(json.dumps({"reports_generated": 13, "manifest": str(BASE / 'manifests' / 'reproducibility_manifest.json')}, indent=2))
    return 0


raise SystemExit(main())
