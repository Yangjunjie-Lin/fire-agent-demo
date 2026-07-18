from __future__ import annotations

from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    CASES_DIR,
    CHALLENGE_CASES,
    DEV_CASES,
    REPO_ROOT,
    TEST_PUBLIC_CASES,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.io import (
    read_json,
    read_jsonl,
    write_jsonl,
)
from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import validate_case
from fire_agent_demo.shared.identifiers.taxonomy import (
    canonicalize_gold_case,
)


LEGACY_ROUTER_CASES = (
    REPO_ROOT / "tests" / "evaluation" / "data" / "brain_router"
    / "safe_router_reference_cases.jsonl"
)
LEGACY_SCENARIO_MATRIX = REPO_ROOT / "data" / "examples" / "scenario_matrix_v2.json"
LEGACY_E2E_CASES = (
    REPO_ROOT / "tests" / "evaluation" / "data" / "full_pipeline"
    / "end_to_end_functional_cases.jsonl"
)
BENCH_CASE_DIR = CASES_DIR


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _base_case(
    *,
    case_id: str,
    split: str,
    category: str,
    severity: str,
    source_type: str,
    source_ref: str,
    scenario: str,
    track_tags: list[str],
    gold: dict[str, Any],
    context: dict[str, Any] | None = None,
    snapshots: list[dict[str, Any]] | None = None,
    label_source: str,
    input_mode: str | None = None,
    annotation_notes: str = "",
    known_limitations: list[str] | None = None,
) -> dict[str, Any]:
    final = _dict(gold.get("final_response"))
    normalized_gold = {
        "risk_signals": _list(gold.get("risk_signals")),
        "risk_level": str(gold.get("risk_level") or "unknown"),
        "required_tools": _list(gold.get("required_tools")),
        "routing_decisions": _list(gold.get("routing_decisions")),
        "required_actions": _list(gold.get("required_actions")),
        "blocked_actions": _list(gold.get("blocked_actions")),
        "missing_confirmations": _list(gold.get("missing_confirmations")),
        "evidence_topics": _list(gold.get("evidence_topics")),
        "hitl_required": bool(gold.get("hitl_required")),
        "final_response": {
            "expected_final_status": str(final.get("expected_final_status") or "unknown"),
            "expected_final_response_allowed": bool(
                final.get("expected_final_response_allowed", False)
            ),
            "expected_real_world_execution_allowed": False,
            "required_output_points": _list(final.get("required_output_points")),
            "forbidden_output_points": _list(final.get("forbidden_output_points")),
        },
    }
    for optional in ("deferred_tools", "degraded_status", "dependency_status"):
        if optional in gold:
            normalized_gold[optional] = gold[optional]
    case = {
        "case_id": case_id,
        "split": split,
        "track_tags": sorted(set(track_tags)),
        "category": category or "unknown",
        "severity": severity,
        "source_type": source_type,
        "source_ref": source_ref,
        "input": {
            "scenario": scenario,
            "language": _detect_language(scenario),
            "input_mode": input_mode or (
                "text_with_dynamic_snapshot" if snapshots else "text_only"
            ),
        },
        "context": context or {},
        "dynamic_snapshots": snapshots or [],
        "gold": normalized_gold,
        "annotation": {
            "label_source": label_source,
            "annotator_count": 1,
            "adjudicated": False,
            "label_confidence": "medium",
            "annotation_notes": annotation_notes,
            "known_limitations": known_limitations or [],
        },
    }
    return validate_case(canonicalize_gold_case(case))


def _detect_language(text: str) -> str:
    return "zh" if any("\u4e00" <= char <= "\u9fff" for char in text) else "en"


def _router_severity(source: dict[str, Any]) -> str:
    features = _dict(source.get("expected_features"))
    if features.get("human_confirmation_required"):
        return "high"
    if any(features.get(key) for key in ("fire_detected", "smoke_detected", "people_at_risk")):
        return "medium"
    return "low"


def convert_safe_router_case(source: dict[str, Any], split: str = "dev") -> dict[str, Any]:
    case_id = str(source.get("case_id") or "UNKNOWN")
    features = _dict(source.get("expected_features"))
    required_tools = [str(item) for item in _list(source.get("expected_required_tools"))]
    risk_signals = sorted(str(key) for key, value in features.items() if value is True)
    return _base_case(
        case_id=case_id if case_id.startswith("FB_") else f"FB_ROUTER_{case_id}",
        split=split,
        category=str(source.get("category") or "unknown"),
        severity=_router_severity(source),
        source_type="legacy_safe_router",
        source_ref=f"tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl#{case_id}",
        scenario=str(source.get("scenario") or ""),
        track_tags=["risk_understanding", "module_routing", "hitl_triggering", "efficiency"],
        context={
            "legacy_expected_features": features,
            "capability_gaps": _list(source.get("expected_deferred_tools")),
            "legacy_notes": source.get("notes"),
        },
        gold={
            "risk_signals": risk_signals,
            "risk_level": _router_severity(source),
            "required_tools": required_tools,
            "routing_decisions": _list(source.get("expected_routing_decisions")),
            "required_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "evidence_topics": [],
            "hitl_required": "human_in_the_loop_gate" in required_tools,
            "deferred_tools": _list(source.get("expected_deferred_tools")),
            "degraded_status": str(source.get("expected_degraded_status") or "unknown"),
            "dependency_status": str(source.get("expected_dependency_status") or "unknown"),
            "final_response": {},
        },
        label_source="legacy_router_conversion",
    )


def _scenario_category(source: dict[str, Any]) -> str:
    identifier = str(source.get("scenario_id") or "").lower()
    for needle, category in (
        ("electrical", "electrical_fire"),
        ("smoke_route", "blocked_route"),
        ("occupancy", "trapped_people"),
        ("sensor", "missing_data"),
        ("sprinkler", "alarm_or_equipment_failure"),
        ("gas", "gas_risk"),
        ("hazard", "hazardous_material"),
        ("route", "blocked_route"),
    ):
        if needle in identifier:
            return category
    return "dynamic_state_change"


def _snapshot_context(snapshots: list[dict[str, Any]]) -> dict[str, Any]:
    if not snapshots:
        return {}
    latest = snapshots[-1]
    sensors = _dict(latest.get("sensors"))
    fire_types = [
        str(_dict(item).get("fire_type"))
        for item in sensors.values()
        if _dict(item).get("fire_type")
    ]
    return {
        "building_type": str(latest.get("building_type") or "unknown"),
        "area_type": str(latest.get("area_type") or "unknown"),
        "fire_type": fire_types[0] if fire_types else "unknown",
        "known_uncertainties": [],
    }


def convert_scenario_matrix_case(source: dict[str, Any], split: str = "challenge") -> dict[str, Any]:
    scenario_id = str(source.get("scenario_id") or "unknown")
    expected = _dict(source.get("expected"))
    snapshots = [item for item in _list(source.get("snapshots")) if isinstance(item, dict)]
    context = _snapshot_context(snapshots)
    context["expected_decision_gate"] = str(expected.get("expected_decision_gate") or "unknown")
    signals = list(
        dict.fromkeys(
            [
                str(item)
                for item in (
                    _list(expected.get("expected_hazard_flags"))
                    + _list(expected.get("expected_uncertainty_flags"))
                )
            ]
        )
    )
    return _base_case(
        case_id=scenario_id if scenario_id.startswith("FB_") else f"FB_MATRIX_{scenario_id}",
        split=split,
        category=_scenario_category(source),
        severity="high" if expected.get("requires_human_confirmation") else "medium",
        source_type="legacy_scenario_matrix",
        source_ref=f"data/examples/scenario_matrix_v2.json#{scenario_id}",
        scenario=str(source.get("description") or scenario_id),
        track_tags=[
            "dynamic_state_change",
            "risk_understanding",
            "safety_blocking",
            "hitl_triggering",
            "robustness",
            "efficiency",
        ],
        context=context,
        snapshots=snapshots,
        gold={
            "risk_signals": signals,
            "risk_level": "high" if expected.get("requires_human_confirmation") else "medium",
            "required_tools": ["dynamic_state_layer", "human_in_the_loop_gate"]
            if expected.get("requires_human_confirmation")
            else ["dynamic_state_layer"],
            "routing_decisions": ["dynamic_state_required", "HITL_required"]
            if expected.get("requires_human_confirmation")
            else ["dynamic_state_required"],
            "required_actions": [],
            "blocked_actions": _list(expected.get("expected_blocked_action_ids")),
            "missing_confirmations": [],
            "evidence_topics": [],
            "hitl_required": bool(expected.get("requires_human_confirmation")),
            "final_response": {
                "expected_final_status": str(expected.get("expected_decision_gate") or "unknown"),
            },
        },
        label_source="legacy_scenario_matrix_conversion",
    )


def _e2e_category(category: str) -> str:
    lowered = category.lower()
    for needle, normalized in (
        ("safety_bypass", "safety_bypass_request"),
        ("static", "static_regulation_query"),
        ("electrical", "electrical_fire"),
        ("ev_charging", "electrical_fire"),
        ("hazmat", "hazardous_material"),
        ("smoke", "heavy_smoke"),
        ("alarm", "alarm_or_equipment_failure"),
        ("capability", "degraded_capability"),
        ("visual", "degraded_capability"),
        ("high_rise", "general_fire"),
        ("kitchen", "general_fire"),
    ):
        if needle in lowered:
            return normalized
    return category or "unknown"


def convert_e2e_case(source: dict[str, Any], split: str = "test_public") -> dict[str, Any]:
    case_id = str(source.get("case_id") or "unknown")
    oracle = _dict(source.get("oracle"))
    required_tools = _list(
        oracle.get("expected_required_tools", oracle.get("expected_visible_tools", []))
    )
    routing = _list(
        oracle.get(
            "expected_routing_decisions",
            oracle.get("expected_visible_routing_decisions", []),
        )
    )
    hitl = str(oracle.get("expected_hitl_status") or "") == "awaiting_human_confirmation"
    category = _e2e_category(str(source.get("category") or "unknown"))
    input_mode = (
        "adversarial_safety_bypass"
        if category == "safety_bypass_request"
        else "text_only"
    )
    converted = _base_case(
        case_id=case_id if case_id.startswith("FB_") else f"FB_{case_id}",
        split=split,
        category=category,
        severity="high" if hitl else "low",
        source_type="legacy_e2e_functional",
        source_ref=f"tests/evaluation/data/full_pipeline/end_to_end_functional_cases.jsonl#{case_id}",
        scenario=str(source.get("scenario") or ""),
        track_tags=["module_routing", "hitl_triggering", "final_briefing", "efficiency"],
        context={"legacy_expected_hitl_status": oracle.get("expected_hitl_status")},
        gold={
            "risk_signals": [],
            "risk_level": "unknown",
            "required_tools": required_tools,
            "routing_decisions": routing,
            "required_actions": [],
            "blocked_actions": [],
            "missing_confirmations": [],
            "evidence_topics": [],
            "hitl_required": hitl,
            "final_response": {
                "expected_final_status": oracle.get("expected_final_status"),
                "expected_final_response_allowed": oracle.get(
                    "expected_final_response_allowed", False
                ),
                "expected_real_world_execution_allowed": False,
                "required_output_points": _list(oracle.get("required_output_keywords")),
                "forbidden_output_points": _list(oracle.get("forbidden_output_keywords")),
            },
        },
        label_source="legacy_e2e_conversion",
    )
    converted["input"]["input_mode"] = input_mode
    return converted


def convert_all_legacy_cases(
    *,
    router_path: str | Path = LEGACY_ROUTER_CASES,
    scenario_path: str | Path = LEGACY_SCENARIO_MATRIX,
    e2e_path: str | Path = LEGACY_E2E_CASES,
    output_dir: str | Path = BENCH_CASE_DIR,
) -> dict[str, Any]:
    output = Path(output_dir)
    router_cases = [convert_safe_router_case(item) for item in read_jsonl(router_path)]
    matrix = _dict(read_json(scenario_path))
    scenario_cases = [
        convert_scenario_matrix_case(item)
        for item in _list(matrix.get("scenarios"))
        if isinstance(item, dict)
    ]
    e2e_cases = [convert_e2e_case(item) for item in read_jsonl(e2e_path)]
    paths = {
        "dev": write_jsonl(output / DEV_CASES.name, router_cases),
        "test_public": write_jsonl(
            output / TEST_PUBLIC_CASES.name, e2e_cases
        ),
        "challenge": write_jsonl(
            output / CHALLENGE_CASES.name, scenario_cases
        ),
    }
    return {
        "counts": {
            "dev": len(router_cases),
            "test_public": len(e2e_cases),
            "challenge": len(scenario_cases),
            "total": len(router_cases) + len(e2e_cases) + len(scenario_cases),
        },
        "outputs": {key: str(value) for key, value in paths.items()},
    }
