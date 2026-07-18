"""Canonical architecture metric gates."""

from __future__ import annotations

from scripts.maintenance.check_canonical_architecture import build_architecture_report


REQUIRED_ZERO_METRICS = (
    "architecture_import_cycle_count",
    "forbidden_dependency_count",
    "production_legacy_import_count",
    "non_agent_brain_online_llm_import_count",
    "multi_stage_file_ownership_count",
    "duplicate_stage_contract_source_count",
    "composer_imports_final_gate_count",
    "release_authority_outside_final_gate_count",
    "presentation_authority_outside_composer_count",
    "output_contract_business_logic_count",
    "final_gate_action_creation_count",
    "orchestrator_non_orchestration_function_count",
    "runtime_sys_path_mutation_count",
    "evaluation_imports_tests_count",
    "duplicate_script_bootstrap_count",
    "real_world_execution_allowed_true_count",
    "paid_api_calls",
)


def test_canonical_architecture_metrics_are_zero() -> None:
    report = build_architecture_report()
    assert report["schema_version"] == "canonical-architecture-report-v1"
    for key in REQUIRED_ZERO_METRICS:
        assert report["metrics"][key] == 0, (key, report["metrics"][key])
