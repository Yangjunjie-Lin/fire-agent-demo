from __future__ import annotations

from unittest.mock import patch

import pytest

from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
from fire_agent_demo.runtime.stages.input import canonicalize_input
from fire_agent_demo.runtime.stages.routing import build_routing_plan


@pytest.fixture
def router_inputs() -> tuple[dict, dict]:
    canonical = canonicalize_input(
        "Electrical room fire with heavy smoke and possible trapped people."
    )
    return canonical, prepare_incident_shell(canonical)


def test_disable_scenario_classification_reexecutes_downstream_without_stage(
    router_inputs,
) -> None:
    canonical, shell = router_inputs
    with patch(
        "fire_agent_demo.runtime.stages.routing.service.classify_scenario",
        side_effect=AssertionError("disabled stage must not execute"),
    ):
        plan = build_routing_plan(
            canonical,
            shell,
            stage_switches={"disable_scenario_classification"},
        )
    assert plan["scenario_classification"]["status"] == "ablated"
    assert plan["risk_profile"]["stage"] != "safe_router_risk_tagging_ablated"
    assert plan["ablation_protocol"] == "true_stage_reexecution"


def test_disable_risk_tagging_reexecutes_evidence_and_routing(router_inputs) -> None:
    canonical, shell = router_inputs
    with patch(
        "fire_agent_demo.runtime.stages.routing.service.tag_risks",
        side_effect=AssertionError("disabled stage must not execute"),
    ):
        plan = build_routing_plan(
            canonical,
            shell,
            stage_switches={"disable_risk_tagging"},
        )
    assert plan["risk_profile"]["status"] == "ablated"
    assert plan["evidence_requirements"]["stage"].startswith(
        "safe_router_evidence_requirement_detection"
    )
    assert plan["module_routing"]["stage"] == "safe_router_module_routing_v1"


def test_disable_evidence_detection_reexecutes_module_routing(router_inputs) -> None:
    canonical, shell = router_inputs
    with patch(
        "fire_agent_demo.runtime.stages.routing.service.detect_evidence_requirements",
        side_effect=AssertionError("disabled stage must not execute"),
    ):
        plan = build_routing_plan(
            canonical,
            shell,
            stage_switches={"disable_evidence_requirement_detection"},
        )
    assert plan["evidence_requirements"]["status"] == "ablated"
    assert plan["module_routing"]["stage"] == "safe_router_module_routing_v1"


def test_disable_module_routing_is_fail_closed_and_not_output_mutation(
    router_inputs,
) -> None:
    canonical, shell = router_inputs
    with patch(
        "fire_agent_demo.runtime.stages.routing.service.build_module_routing",
        side_effect=AssertionError("disabled stage must not execute"),
    ):
        plan = build_routing_plan(
            canonical,
            shell,
            stage_switches={"disable_module_routing_policy"},
        )
    assert plan["selected_tools"] == []
    assert plan["dependency_check"]["status"] == "failed"
    assert plan["degraded_mode"]["soft_release_prohibited"] is True
    assert plan["stage_switches"] == ["disable_module_routing_policy"]
