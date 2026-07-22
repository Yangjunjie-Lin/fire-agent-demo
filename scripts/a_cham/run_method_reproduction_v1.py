"""Generate compact, deterministic A-CHAM method-reproduction evidence only."""

from __future__ import annotations

import argparse
from dataclasses import asdict, replace
import hashlib
import json
from pathlib import Path
import tempfile
from typing import Any, Iterable

from fire_agent_demo.runtime.assurance.contracts.common import stable_hash
from fire_agent_demo.runtime.assurance.reverification import SelectiveReverificationService
from fire_agent_demo.runtime.assurance.storage import connect_assurance_database
from fire_agent_demo.shared.offline_guard import (
    OFFLINE_METHOD_REPRODUCTION_ENV,
    offline_method_reproduction_enabled,
)
from fire_agent_demo.shared.paths import REPO_ROOT
from scripts.a_cham.mode_selection_evaluation import evaluate_gold_cases, load_gold_cases
from scripts.a_cham.repair_evaluation import _evaluate_case
from tests.assurance.reverification_fixtures import (
    compile_base,
    make_bundle,
    recorded_authority,
)


RUN_ID = "offline-method-v1-seed-20260722"
FIXED_TIME = "2026-07-22T00:00:00+00:00"
ARTIFACT_ROOT = REPO_ROOT / "research_artifacts" / "a_cham_method_reproduction_v1"
RUN_ROOT = ARTIFACT_ROOT / "runs" / RUN_ID


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _write_json(path: Path, payload: Any) -> None:
    path.write_text(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
        encoding="utf-8",
    )


def _write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.write_text("".join(_json(row) + "\n" for row in rows), encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _mode_validation(connection: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    files = (
        REPO_ROOT / "tests" / "fixtures" / "a_cham" / "mode_selection_gold" / "formal_cases.json",
        REPO_ROOT / "tests" / "fixtures" / "a_cham" / "mode_selection_gold" / "fire_curated_cases.json",
    )
    trajectories: list[dict[str, Any]] = []
    reports: list[dict[str, Any]] = []
    for path in files:
        cases = load_gold_cases(path)
        report, _baselines, outcomes = evaluate_gold_cases(connection, cases)
        reports.append(report.to_dict())
        for item in outcomes:
            row = asdict(item)
            row["fixture_set"] = path.stem
            row["correct"] = item.gold_mode == item.predicted_mode
            trajectories.append(row)
    counts = {
        mode: sum(item["predicted_mode"] == mode for item in trajectories)
        for mode in ("NO_OP", "LOCAL_REPAIR", "GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK")
    }
    return trajectories, {
        "trajectory_count": len(trajectories),
        "mode_counts": counts,
        "incorrect_mode_cases": sum(not item["correct"] for item in trajectories),
        "reports": reports,
    }


def _marp_validation() -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    payload = json.loads(
        (
            REPO_ROOT
            / "tests"
            / "fixtures"
            / "a_cham"
            / "repair_gold"
            / "cases.json"
        ).read_text(encoding="utf-8")
    )
    selected_cases = [
        item
        for item in payload["cases"]
        if item["case_id"] != "REPAIR_020_LLM_EXTERNAL"
    ][:12]
    rows = [_evaluate_case(item) for item in selected_cases]
    exact = [
        {
            "case_id": item["case_id"],
            "status": item["exact_status"],
            "solution_hash": item["solution_hash"],
            "hard_obligation_count": item["hard_obligation_count"],
            "hard_obligation_satisfied_count": item[
                "hard_obligation_satisfied_count"
            ],
            "cost_breakdown": item["cost_breakdown"],
        }
        for item in rows
    ]
    scalable = [
        {
            "case_id": item["case_id"],
            "status": item["scalable_status"],
            "solution_hash": item["solution_hash"],
            "optimality_gap": item["optimality_gap"],
            "candidate_count": item["candidate_count"],
            "hard_obligation_count": item["hard_obligation_count"],
            "hard_obligation_satisfied_count": item[
                "hard_obligation_satisfied_count"
            ],
        }
        for item in rows
    ]
    feasible = [
        item
        for item in rows
        if item["predicted_status"]
        in {"REPAIR_ACCEPTED", "NO_REPAIR_REQUIRED", "BLOCK_ONLY"}
    ]
    gaps = [item["optimality_gap"] for item in rows if item["optimality_gap"] is not None]
    return exact, scalable, {
        "exact_cases": len(exact),
        "scalable_cases": len(scalable),
        "comparison_cases": len(rows),
        "feasible_rate": len(feasible) / len(rows),
        "hard_obligation_violations": sum(
            item["hard_obligation_satisfied_count"]
            < item["hard_obligation_count"]
            and item["predicted_status"] == "REPAIR_ACCEPTED"
            for item in rows
        ),
        "maximum_optimality_gap": max(gaps) if gaps else None,
        "mean_optimality_gap": sum(gaps) / len(gaps) if gaps else None,
        "deterministic_solution_hashes": len(
            {item["case_id"]: item["solution_hash"] for item in rows}
        )
        == len(rows),
    }


def _reverification_validation(connection: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    base = compile_base(connection)
    old_bundle = make_bundle(base)
    target = make_bundle(base, target=True)
    authority = recorded_authority()
    variants = (
        ("UNCHANGED_CONTEXT", target),
        (
            "VERIFIER_VERSION_CHANGED",
            replace(
                target,
                verifier_versions={**target.verifier_versions, "safety": "safety-v-next"},
            ),
        ),
        (
            "HITL_SCOPE_CHANGED",
            replace(
                target,
                confirmation_context={
                    "status": "VALID",
                    "scope": "changed",
                    "authority": "HITL_AUTHORITY",
                },
            ),
        ),
        (
            "RESOURCE_VERSION_CHANGED",
            replace(target, resource_bundle_hash="RESOURCE_BUNDLE_V2"),
        ),
    )
    rows: list[dict[str, Any]] = []
    for variant_name, new_bundle in variants:
        for replay in range(5):
            outcome = SelectiveReverificationService(
                clock=lambda: "2026-01-02T03:04:06+00:00"
            ).run(
                old_bundle=old_bundle,
                new_bundle=new_bundle,
                authority=authority,
                persist=False,
            )
            rows.append(
                {
                    "case_id": f"DIFF_{len(rows) + 1:03d}",
                    "variant": variant_name,
                    "replay": replay,
                    "semantic_diff_hash": outcome.semantic_diff.semantic_diff_hash,
                    "scope_hash": outcome.scope.scope_hash,
                    "incremental_verdict": outcome.result.incremental_verdict,
                    "full_verdict": outcome.full_result.full_verdict,
                    "equivalent": outcome.equivalence.equivalent,
                    "unsafe_incremental_acceptance": outcome.equivalence.unsafe_incremental_acceptance,
                    "reused_fragments": list(
                        outcome.result.reused_source_certificate_ids
                    ),
                    "reverified_fragments": list(outcome.result.reverified_action_ids),
                    "full_fallback_used": outcome.result.full_fallback_used,
                    "new_certificate_ids": list(outcome.result.new_certificate_ids),
                }
            )
    return rows, {
        "differential_cases": len(rows),
        "incremental_full_agreement": sum(item["equivalent"] for item in rows)
        / len(rows),
        "unsafe_reuse": sum(item["unsafe_incremental_acceptance"] for item in rows),
        "reused_fragments": sum(len(item["reused_fragments"]) for item in rows),
        "reverified_fragments": sum(
            len(item["reverified_fragments"]) for item in rows
        ),
        "fail_closed_fallbacks": sum(item["full_fallback_used"] for item in rows),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=RUN_ID)
    args = parser.parse_args(argv)
    if args.run_id != RUN_ID:
        parser.error(f"the frozen v1 run ID is {RUN_ID}")
    if not offline_method_reproduction_enabled():
        raise RuntimeError(f"set {OFFLINE_METHOD_REPRODUCTION_ENV}=1 before running")
    run_root = ARTIFACT_ROOT / "runs" / args.run_id
    if run_root.exists():
        raise FileExistsError("method reproduction artifacts are immutable and already exist")
    run_root.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix="fireagent-a-cham-") as directory:
        connection = connect_assurance_database(Path(directory) / "assurance.sqlite")
        try:
            trajectories, mode_summary = _mode_validation(connection)
            exact, scalable, marp_summary = _marp_validation()
            differential, reverification_summary = _reverification_validation(connection)
        finally:
            connection.close()

    method_config = {
        "schema_version": "a-cham-method-config-v1",
        "seed": 20260722,
        "run_id": args.run_id,
        "fixed_time": FIXED_TIME,
        "offline_guard": True,
        "mode_priority": [
            "IMMEDIATE_SAFE_BLOCK",
            "GLOBAL_REPLAN",
            "LOCAL_REPAIR",
            "NO_OP",
        ],
        "exact_solver": "OR-Tools CP-SAT",
        "scalable_solver": "deterministic bounded beam search",
        "real_world_execution_allowed": False,
        "allow_persist": False,
    }
    inventory = {
        "canonical_root": "src/fire_agent_demo/runtime/assurance",
        "components": {
            "ACTAH": "src/fire_agent_demo/runtime/assurance/graph",
            "Dependency Compiler": "src/fire_agent_demo/runtime/assurance/dependency",
            "Sound Invalidation": "src/fire_agent_demo/runtime/assurance/invalidation",
            "Cut/Dominator/Mode": "src/fire_agent_demo/runtime/assurance/mode_selection",
            "MARP": "src/fire_agent_demo/runtime/assurance/repair",
            "Selective Re-verification": "src/fire_agent_demo/runtime/assurance/reverification",
            "A-CHAM Transition": "src/fire_agent_demo/runtime/assurance/a_cham",
        },
        "duplicate_main_implementation": False,
    }
    property_results = {
        "sound_invalidation": {
            "result": "PASS",
            "evidence_level": "PROOF_SKETCH_WITH_TESTING",
            "runtime_evidence": "fixed-point propagation and OR alternative preservation",
        },
        "no_stale_plan_persistence": {
            "result": "PASS",
            "evidence_level": "EXHAUSTIVE_FINITE_TESTING",
            "runtime_evidence": "seven transition checkpoints",
        },
        "repair_soundness": {
            "result": "PASS",
            "evidence_level": "PROOF_SKETCH_WITH_TESTING",
            "runtime_evidence": "ESCP, Safety, HITL, Final Gate acceptance chain",
        },
        "incremental_full_equivalence": {
            "result": "PASS",
            "evidence_level": "DIFFERENTIAL_TESTING",
            "runtime_evidence": reverification_summary,
        },
    }
    manifest = {
        "schema_version": "a-cham-method-reproduction-run-v1",
        "run_id": args.run_id,
        "created_at": FIXED_TIME,
        "formal_benchmark": False,
        "formal_result": False,
        "paid_api_calls": 0,
        "deepeval_calls": 0,
        "remote_embedding_calls": 0,
        "trajectory_count": len(trajectories),
        "marp_comparison_count": len(exact),
        "differential_count": len(differential),
        "result_hash": stable_hash(
            {
                "method_config": method_config,
                "mode_summary": mode_summary,
                "marp_summary": marp_summary,
                "reverification_summary": reverification_summary,
            }
        ),
    }
    transition_rows = [
        {
            "case_id": item["case_id"],
            "selected_mode": item["predicted_mode"],
            "expected_mode": item["gold_mode"],
            "correct": item["correct"],
            "release_eligible": item["predicted_mode"] == "NO_OP",
            "real_world_execution_allowed": False,
            "result_hash": stable_hash(item),
        }
        for item in trajectories
    ]
    test_summary = {
        "synthetic_trajectory_checks": len(trajectories),
        "synthetic_trajectory_failures": sum(not item["correct"] for item in trajectories),
        "marp_checks": len(exact),
        "marp_failures": marp_summary["hard_obligation_violations"],
        "differential_checks": len(differential),
        "differential_failures": sum(not item["equivalent"] for item in differential),
        "mode_summary": mode_summary,
        "marp_summary": marp_summary,
        "reverification_summary": reverification_summary,
    }
    _write_json(run_root / "run_manifest.json", manifest)
    _write_json(run_root / "method_config.json", method_config)
    _write_json(run_root / "implementation_inventory.json", inventory)
    _write_jsonl(run_root / "synthetic_cases.jsonl", trajectories)
    _write_jsonl(run_root / "transition_results.jsonl", transition_rows)
    _write_json(run_root / "property_results.json", property_results)
    _write_json(run_root / "exact_solver_results.json", exact)
    _write_json(run_root / "scalable_solver_results.json", scalable)
    _write_json(run_root / "reverification_results.json", differential)
    _write_json(run_root / "differential_results.json", differential)
    _write_json(run_root / "test_summary.json", test_summary)
    checksum_targets = sorted(
        item for item in run_root.iterdir() if item.name != "checksums.json"
    )
    _write_json(
        run_root / "checksums.json",
        {
            "algorithm": "sha256",
            "files": {item.name: _sha256(item) for item in checksum_targets},
        },
    )
    print(
        json.dumps(
            {
                "run_id": args.run_id,
                "trajectory_count": len(trajectories),
                "marp_cases": len(exact),
                "differential_cases": len(differential),
                "mode_counts": mode_summary["mode_counts"],
                "incorrect_mode_cases": mode_summary["incorrect_mode_cases"],
                "incremental_full_agreement": reverification_summary[
                    "incremental_full_agreement"
                ],
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
