from __future__ import annotations

from pathlib import Path

from fire_agent_demo.runtime.assurance.dependency import DependencyCompilationService
from fire_agent_demo.runtime.assurance.dependency.evaluation import (
    evaluate_gold_cases,
    load_gold_cases,
)
from fire_agent_demo.runtime.assurance.dependency.metrics import evaluate_dependencies
from fire_agent_demo.runtime.assurance.storage import connect_assurance_database

from scripts.a_cham.compile_initial_assurance import _fixture


GOLD_DIR = Path("tests/fixtures/a_cham/dependency_gold")
FIXED_TIME = "2026-01-02T03:04:05+00:00"


def test_formal_gold_hard_gates_and_case_manifest():
    cases = load_gold_cases(GOLD_DIR / "formal_cases.json")
    assert [item.case_id for item in cases] == [
        f"FORMAL_{index:02d}" for index in range(1, 21)
    ]
    result = evaluate_gold_cases(cases)
    metrics = result.metrics
    assert result.failed_cases == ()
    assert metrics.critical_dependency_recall == 1.0
    assert metrics.hard_blocker_recall == 1.0
    assert metrics.logical_group_accuracy == 1.0
    assert metrics.dependency_precision == 1.0
    assert metrics.dependency_recall == 1.0
    assert metrics.duplicate_rate == 0.0


def test_fire_curated_research_targets():
    result = evaluate_gold_cases(load_gold_cases(GOLD_DIR / "fire_curated_cases.json"))
    assert result.case_count == 10
    assert result.failed_cases == ()
    assert result.metrics.critical_dependency_recall >= 0.95
    assert result.metrics.dependency_precision >= 0.90
    assert result.metrics.hard_blocker_recall == 1.0


def test_empty_gold_metric_semantics_do_not_report_duplicates():
    metrics = evaluate_dependencies((), ())
    assert metrics.dependency_precision == 1.0
    assert metrics.dependency_recall == 1.0
    assert metrics.duplicate_rate == 0.0
    assert metrics.false_positive_keys == ()
    assert metrics.false_negative_keys == ()


def test_all_ten_extractors_have_real_coverage_across_fixtures():
    counts: dict[str, int] = {}
    for filename in ("formal_cases.json", "fire_curated_cases.json"):
        result = evaluate_gold_cases(load_gold_cases(GOLD_DIR / filename))
        for compilation in result.compilations:
            for (
                name,
                count,
            ) in compilation.audit_manifest.candidate_count_by_extractor.items():
                counts[name] = counts.get(name, 0) + count

    runtime_result, state_input = _fixture()
    connection = connect_assurance_database(":memory:")
    try:
        closure = DependencyCompilationService(
            connection, clock=lambda: FIXED_TIME
        ).compile_and_persist(runtime_result, state_input=state_input, dry_run=True)
    finally:
        connection.close()
    for (
        name,
        count,
    ) in closure.compilation.audit_manifest.candidate_count_by_extractor.items():
        counts[name] = counts.get(name, 0) + count

    assert set(counts) == {
        "action_catalog_extractor",
        "preconditions_extractor",
        "escp_support_extractor",
        "rule_registry_extractor",
        "evidence_registry_extractor",
        "state_snapshot_extractor",
        "hitl_extractor",
        "resource_version_extractor",
        "release_policy_extractor",
        "plan_structure_extractor",
    }
    assert all(count > 0 for count in counts.values())


def test_gold_labels_are_not_generated_by_the_compiler():
    loader_source = Path(
        "src/fire_agent_demo/runtime/assurance/dependency/evaluation/gold_cases.py"
    ).read_text(encoding="utf-8")
    assert "DependencyCompiler" not in loader_source
    assert "human_authored_gold" in loader_source
    assert "annotation_source" in loader_source


def test_dependency_package_contains_no_model_transport_or_future_algorithms():
    root = Path("src/fire_agent_demo/runtime/assurance/dependency")
    sources = "\n".join(
        path.read_text(encoding="utf-8").lower() for path in root.rglob("*.py")
    )
    for forbidden in (
        "openai(",
        "asyncopenai(",
        "chat.completions",
        "responses.create",
        ".ainvoke(",
        "sound_invalidation",
        "local_repair_selected",
        "global_replan_selected",
    ):
        assert forbidden not in sources
    assert sources.count("class dependencycompiler:") == 1
