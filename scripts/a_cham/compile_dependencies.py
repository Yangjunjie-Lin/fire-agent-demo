"""Compile, persist, read back, and evaluate Prompt 5 dependencies offline."""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.dependency.evaluation import (
    evaluate_gold_cases,
    load_gold_cases,
)
from fire_agent_demo.runtime.assurance.dependency.evaluation.reports import (
    evaluation_report,
)
from fire_agent_demo.runtime.assurance.storage import (
    DependencyCandidateRepository,
    DependencyCompilationRepository,
    connect_assurance_database,
)

from scripts.a_cham.compile_initial_assurance import _fixture


FIXED_TIME = "2026-01-02T03:04:05+00:00"
GOLD_DIRECTORY = Path("tests/fixtures/a_cham/dependency_gold")


def _gold_summary() -> dict[str, object]:
    summary: dict[str, object] = {}
    for name in ("formal_cases.json", "fire_curated_cases.json"):
        result = evaluate_gold_cases(load_gold_cases(GOLD_DIRECTORY / name))
        summary[Path(name).stem] = evaluation_report(result)
    return summary


def _gate_passed(gold: dict[str, object]) -> bool:
    formal = gold["formal_cases"]["metrics"]  # type: ignore[index]
    fire = gold["fire_curated_cases"]["metrics"]  # type: ignore[index]
    return bool(
        formal["critical_dependency_recall"] == 1.0
        and formal["hard_blocker_recall"] == 1.0
        and formal["logical_group_accuracy"] == 1.0
        and not formal["false_positive_keys"]
        and fire["critical_dependency_recall"] >= 0.95
        and fire["dependency_precision"] >= 0.90
        and fire["hard_blocker_recall"] == 1.0
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, help="explicit local SQLite database")
    parser.add_argument("--output", required=True, help="audit summary JSON path")
    args = parser.parse_args(argv)

    runtime_result, state_input = _fixture()
    connection = connect_assurance_database(args.db)
    try:
        closure = DependencyCompilationService(
            connection, clock=lambda: FIXED_TIME
        ).compile_and_persist(runtime_result, state_input=state_input)
        stored_record = DependencyCompilationRepository(connection).get(
            closure.compilation_record.compilation_id
        )
        stored_candidates = DependencyCandidateRepository(
            connection
        ).list_by_compilation(closure.compilation_record.compilation_id)
        gold = _gold_summary()
        graph_validation = closure.actah_graph.validate(at_time=FIXED_TIME)
        summary = {
            "plan_version_id": closure.initial_bundle.plan_version.plan_version_id,
            "snapshot_id": closure.initial_bundle.state_snapshot.snapshot_id,
            "compilation_id": closure.compilation_record.compilation_id,
            "compilation_hash": closure.compilation.compilation_hash,
            "compiler_version": closure.compilation.compiler_version,
            "candidate_count": len(closure.compilation.candidates),
            "validated_count": len(closure.compilation.validated_candidates),
            "rejected_count": len(closure.compilation.rejected_candidates),
            "conflicted_count": len(closure.compilation.conflicted_candidates),
            "compiled_dependency_count": len(closure.compilation.compiled_dependencies),
            "dependency_count_by_type": dict(
                sorted(
                    Counter(
                        item.dependency_type
                        for item in closure.compilation.compiled_dependencies
                    ).items()
                )
            ),
            "logical_group_count": len(closure.compilation.logical_groups),
            "completeness_status": closure.compilation.status,
            "critical_missing_dependencies": list(
                closure.compilation.completeness_report.missing_critical_dependencies
            ),
            "hard_blockers_found": list(
                closure.compilation.completeness_report.compiled_hard_blockers
            ),
            "hard_blockers_missing": list(
                closure.compilation.completeness_report.missing_hard_blockers
            ),
            "dependency_completeness_assumption_satisfied": closure.compilation.completeness_report.dependency_completeness_assumption_satisfied,
            "certificate_statuses": {
                item.certificate_id: item.verification_status
                for item in closure.certificates
            },
            "certificate_release_eligibility": {
                item.certificate_id: item.release_eligibility
                for item in closure.certificates
            },
            "actah_graph_id": closure.actah_graph.graph_id,
            "actah_fingerprint": closure.actah_graph.fingerprint(),
            "actah_valid": graph_validation.is_valid,
            "round_trip": {
                "compilation_record": stored_record == closure.compilation_record,
                "candidate_count": len(stored_candidates),
                "candidate_hashes_match": [
                    item.candidate_id for item in stored_candidates
                ]
                == [item.candidate_id for item in closure.compilation.candidates],
            },
            "already_exists": closure.already_exists,
            "gold_evaluation": gold,
            "gate_passed": _gate_passed(gold),
            "real_world_execution_allowed": False,
            "allow_persist": False,
        }
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(
            json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        print(json.dumps(summary, indent=2, sort_keys=True))
        return (
            0 if summary["gate_passed"] and all(summary["round_trip"].values()) else 1
        )  # type: ignore[union-attr]
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
