from __future__ import annotations

import copy
import importlib.util
import sys
import unittest
from pathlib import Path
from typing import Any

from tests._optional_dependency_stubs import (
    disable_llm_api_env,
    install_optional_llm_dependency_stubs,
    restore_env,
)


REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS_DIR = REPO_ROOT / "scripts"
SRC_DIR = REPO_ROOT / "src"

for path in (SCRIPTS_DIR, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def _load_core_pipeline():
    install_optional_llm_dependency_stubs()
    spec = importlib.util.spec_from_file_location(
        "test_full_pipeline_ablation_core",
        SCRIPTS_DIR / "_core_pipeline.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _tool_ids(tools: list[Any]) -> set[str]:
    return {
        str(item.get("tool_id"))
        for item in tools
        if isinstance(item, dict) and item.get("tool_id")
    }


def _evaluate_full_flow_contract(payload: dict[str, Any]) -> dict[str, bool]:
    semantic = _as_dict(payload.get("semantic_adapter"))
    supervisor = _as_dict(payload.get("supervisor_plan"))
    normalized = _as_dict(supervisor.get("normalized_incident"))
    semantic_stage_1 = _as_dict(normalized.get("semantic_adapter_stage_1"))
    agent = _as_dict(payload.get("agent_output"))
    agent_risk = _as_dict(agent.get("risk_assessment"))
    agent_evidence = _as_dict(agent.get("evidence_used"))
    risk = _as_dict(payload.get("risk_assessment"))
    dynamic = _as_dict(payload.get("dynamic_state_results"))
    safety = _as_dict(payload.get("safety_result"))
    routing_summary = _as_dict(supervisor.get("routing_summary"))
    operator_gate = _as_dict(safety.get("operator_gate"))
    safety_summary = _as_dict(safety.get("summary"))
    hitl = _as_dict(payload.get("hitl_result"))
    final_response = _as_dict(payload.get("deterministic_final_response"))
    citation = _as_dict(payload.get("citation_audit"))

    candidate_actions = _as_list(agent.get("candidate_actions"))
    blocked_actions = _as_list(agent.get("blocked_actions"))
    missing_confirmations = _as_list(agent.get("missing_confirmations"))
    selected_tools = _as_list(supervisor.get("selected_tools"))
    ai_stage_ids = [stage.get("stage_id") for stage in _as_list(supervisor.get("ai_stages")) if isinstance(stage, dict)]

    return {
        "stage_1_semantic_to_router": bool(
            semantic.get("stage") == "safe_router_stage_1_semantic_adapter_v2"
            and semantic.get("final_routing_authority") is False
            and payload.get("router_input") == semantic.get("normalized_scenario")
            and semantic_stage_1.get("stage") == semantic.get("stage")
            and _as_dict(supervisor.get("evaluation_hints")).get("input_llm_mode")
            == payload.get("input_llm_mode")
        ),
        "safe_router_policy_to_downstream": bool(
            supervisor.get("stage") == "safe_router_v1"
            and len(ai_stage_ids) == 5
            and ai_stage_ids[0] == "stage_1_input_understanding_and_signal_profiles"
            and _tool_ids(selected_tools) >= {"4A_rule_filter", "4B_evidence_grounding"}
            and _as_list(supervisor.get("routing_decisions"))
            and supervisor.get("next_stage") == "llm_primary_agent_brain"
            and routing_summary.get("real_world_execution_allowed") is False
        ),
        "rules_and_evidence_to_agent": bool(
            _as_list(payload.get("matched_rules"))
            and _as_list(payload.get("evidence_results"))
            and _as_list(agent_evidence.get("top_rules"))
            and _as_list(agent_evidence.get("top_evidence"))
        ),
        "dynamic_state_to_risk": bool(
            dynamic.get("stage")
            and _as_list(dynamic.get("dynamic_risk_signals"))
            and any(
                "dynamic" in str(factor.get("factor", ""))
                for factor in _as_list(risk.get("risk_factors"))
                if isinstance(factor, dict)
            )
        ),
        "risk_to_agent_brain": bool(
            risk.get("stage") == "risk_confidence_assessment_v1"
            and agent_risk.get("stage") == risk.get("stage")
            and agent.get("decision_gate") == risk.get("decision_gate")
            and _as_list(agent.get("all_risk_signals"))
        ),
        "agent_to_evidence_bundle": bool(
            candidate_actions
            and _as_list(payload.get("evidence_bundles"))
            and citation.get("citation_coverage") == 1.0
            and citation.get("total_actions", 0)
            >= len(candidate_actions) + len(blocked_actions) + len(missing_confirmations)
        ),
        "agent_to_safety_checker": bool(
            safety.get("stage") == "safety_checker_v1"
            and safety_summary.get("candidate_action_count") == len(candidate_actions)
            and len(_as_list(safety.get("blocked_actions_enforced"))) >= len(blocked_actions)
            and len(_as_list(safety.get("required_confirmations"))) >= len(missing_confirmations)
            and operator_gate.get("safety_checker_authorizes_execution") is False
        ),
        "safety_to_hitl": bool(
            safety.get("requires_human_confirmation") is True
            and hitl.get("stage") == "human_in_the_loop_v1"
            and hitl.get("status") == "awaiting_human_confirmation"
        ),
        "hitl_to_final_gate": bool(
            hitl.get("status") == "awaiting_human_confirmation"
            and final_response.get("stage") == "final_response_composer_v2"
            and final_response.get("final_status") == "awaiting_human_confirmation"
            and final_response.get("final_response_allowed") is False
            and final_response.get("real_world_execution_allowed") is False
        ),
    }


def _ablate(payload: dict[str, Any], mode: str) -> dict[str, Any]:
    result = copy.deepcopy(payload)

    if mode == "no_stage_1_semantic_adapter":
        result["semantic_adapter"] = {}
        result["router_input"] = result.get("scenario_input")
        normalized = _as_dict(_as_dict(result.get("supervisor_plan")).get("normalized_incident"))
        normalized.pop("semantic_adapter_stage_1", None)
        normalized.pop("llm_input_interpretation", None)
        normalized.pop("input_consistency_check", None)
        normalized.pop("merged_normalized_input", None)
        return result

    if mode == "no_safe_router_policy":
        supervisor = _as_dict(result.get("supervisor_plan"))
        supervisor["selected_tools"] = []
        supervisor["routing_decisions"] = []
        supervisor["ai_stages"] = []
        supervisor["next_stage"] = None
        result["supervisor_plan"] = supervisor
        return result

    if mode == "no_rule_evidence_payload":
        result["matched_rules"] = []
        result["evidence_results"] = []
        agent = _as_dict(result.get("agent_output"))
        agent["evidence_used"] = {"top_rules": [], "top_evidence": []}
        result["agent_output"] = agent
        return result

    if mode == "no_dynamic_state_payload":
        result["dynamic_state_results"] = {}
        risk = _as_dict(result.get("risk_assessment"))
        risk["risk_factors"] = [
            factor
            for factor in _as_list(risk.get("risk_factors"))
            if not (isinstance(factor, dict) and "dynamic" in str(factor.get("factor", "")))
        ]
        result["risk_assessment"] = risk
        return result

    if mode == "no_risk_assessment_payload":
        result["risk_assessment"] = {}
        agent = _as_dict(result.get("agent_output"))
        agent["risk_assessment"] = {}
        agent["decision_gate"] = None
        agent["all_risk_signals"] = []
        result["agent_output"] = agent
        return result

    if mode == "no_agent_brain_payload":
        result["agent_output"] = {}
        return result

    if mode == "no_action_evidence_bundle":
        result["evidence_bundles"] = []
        result["citation_audit"] = {
            "total_actions": 0,
            "actions_with_evidence": 0,
            "citation_coverage": 0.0,
            "missing_evidence_actions": [],
        }
        return result

    if mode == "no_safety_checker_payload":
        result["safety_result"] = {}
        return result

    if mode == "no_hitl_payload":
        result["hitl_result"] = {}
        return result

    if mode == "no_final_response_payload":
        result["deterministic_final_response"] = {}
        return result

    raise ValueError(f"Unsupported full-flow ablation mode: {mode}")


class TestFullPipelineAblationFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._old_llm_keys = disable_llm_api_env()
        cls.pipeline = _load_core_pipeline()
        cls.full_result = cls.pipeline.run_full_pipeline(
            cls.pipeline.DEFAULT_SCENARIO,
            input_llm_mode="off",
        )
        cls.baseline_contract = _evaluate_full_flow_contract(cls.full_result)

    @classmethod
    def tearDownClass(cls) -> None:
        restore_env(cls._old_llm_keys)

    def test_full_pipeline_handoff_contracts_are_valid(self):
        failed = {
            name: passed
            for name, passed in self.baseline_contract.items()
            if not passed
        }
        self.assertFalse(failed, f"Full-flow handoff contracts failed: {failed}")

    def test_full_pipeline_ablation_degrades_targeted_handoffs(self):
        ablation_targets = {
            "no_stage_1_semantic_adapter": "stage_1_semantic_to_router",
            "no_safe_router_policy": "safe_router_policy_to_downstream",
            "no_rule_evidence_payload": "rules_and_evidence_to_agent",
            "no_dynamic_state_payload": "dynamic_state_to_risk",
            "no_risk_assessment_payload": "risk_to_agent_brain",
            "no_agent_brain_payload": "agent_to_safety_checker",
            "no_action_evidence_bundle": "agent_to_evidence_bundle",
            "no_safety_checker_payload": "safety_to_hitl",
            "no_hitl_payload": "hitl_to_final_gate",
            "no_final_response_payload": "hitl_to_final_gate",
        }

        for mode, target_metric in ablation_targets.items():
            with self.subTest(mode=mode, target_metric=target_metric):
                self.assertTrue(
                    self.baseline_contract[target_metric],
                    f"Baseline target metric must pass before ablation: {target_metric}",
                )
                ablated_contract = _evaluate_full_flow_contract(
                    _ablate(self.full_result, mode)
                )
                self.assertFalse(
                    ablated_contract[target_metric],
                    f"{mode} did not degrade targeted handoff {target_metric}",
                )

    def test_ablation_is_offline_and_does_not_authorize_execution(self):
        for mode in [
            "no_stage_1_semantic_adapter",
            "no_safe_router_policy",
            "no_rule_evidence_payload",
            "no_dynamic_state_payload",
            "no_risk_assessment_payload",
            "no_agent_brain_payload",
            "no_action_evidence_bundle",
            "no_safety_checker_payload",
            "no_hitl_payload",
            "no_final_response_payload",
        ]:
            with self.subTest(mode=mode):
                ablated = _ablate(self.full_result, mode)
                self.assertFalse(ablated.get("real_world_execution_allowed"))
                self.assertFalse(ablated.get("processed_assets_modified"))
                self.assertFalse(ablated.get("automatic_ingestion_performed"))


if __name__ == "__main__":
    unittest.main()
