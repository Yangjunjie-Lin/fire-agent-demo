"""Call-spy tests: SAFE-Router must gate real Normative Rule / Knowledge-Evidence / Operational State module execution."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
from fire_agent_demo.runtime.stages.context.execution import (
    execute_selected_modules,
    selected_layer_plan,
)
from fire_agent_demo.runtime.stages.input import canonicalize_input
from fire_agent_demo.runtime.stages.routing import build_routing_plan


REPO_ROOT = Path(__file__).resolve().parents[3]


def _load_pipeline():
    from fire_agent_demo.control_planes.scenario_runner import result_views as module
    from fire_agent_demo.runtime.pipeline import orchestrator as _orch

    module.run_full_pipeline = _orch.run_full_pipeline
    module.DEFAULT_SCENARIO = _orch.DEFAULT_SCENARIO
    module.TIMED_MODULE_KEYS = getattr(_orch, "TIMED_MODULE_KEYS", ())
    return module


def _plan_forcing(
    *,
    rule: bool = True,
    evidence: bool = True,
    dynamic: bool = True,
) -> dict[str, Any]:
    return {
        "selected_tools": [
            {"tool_id": "4A_rule_filter", "required": rule},
            {"tool_id": "4B_evidence_grounding", "required": evidence},
            {"tool_id": "4C_dynamic_state_tools", "required": dynamic},
        ],
        "incident_features": {
            "evidence_needed": evidence,
            "dynamic_state_needed": dynamic,
            "hitl_level": "required",
        },
        "deferred_tools": [],
    }


def _shell(scenario: str) -> dict[str, Any]:
    return prepare_incident_shell(canonicalize_input(scenario))


def test_canonicalizer_and_router_run_before_module_execution(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    order: list[str] = []
    pipeline = _load_pipeline()

    def fake_canonicalize(scenario, **kwargs):
        order.append("input_canonicalizer")
        return canonicalize_input(scenario, **kwargs)

    def fake_shell(canonical, **kwargs):
        order.append("incident_parsing")
        return prepare_incident_shell(canonical, **kwargs)

    def fake_router(canonical, shell, **kwargs):
        order.append("safe_router")
        assert shell.get("modules_executed") is False
        assert shell.get("rule_matches", {}).get("status") == "pending_router"
        return build_routing_plan(canonical, shell, **kwargs)

    def fake_execute(shell, plan, **kwargs):
        order.append("selected_module_execution")
        assert order.index("safe_router") < order.index("selected_module_execution")
        return execute_selected_modules(shell, plan, **kwargs)

    import fire_agent_demo.runtime.stages.input as input_package
    import fire_agent_demo.runtime.stages.input.incident_shell as beh
    import fire_agent_demo.runtime.stages.routing as safe_router_package
    import fire_agent_demo.runtime.stages.context.execution as ec

    monkeypatch.setattr(input_package, "canonicalize_input", fake_canonicalize)
    monkeypatch.setattr(beh, "prepare_incident_shell", fake_shell)
    monkeypatch.setattr(safe_router_package, "build_routing_plan", fake_router)
    monkeypatch.setattr(ec, "execute_selected_modules", fake_execute)

    result = pipeline.run_full_pipeline(
        "商场起火，浓烟较大。",
        agent_brain_mode="deterministic",
    )
    assert order[:4] == [
        "input_canonicalizer",
        "incident_parsing",
        "safe_router",
        "selected_module_execution",
    ]
    assert result["pipeline_order"][0] == "input_canonicalizer"
    assert result["pipeline_order"][2] == "safe_router"
    assert result["pipeline_order"][3] == "selected_module_execution"
    assert result["real_world_execution_allowed"] is False


def test_router_executes_only_selected_modules() -> None:
    shell = _shell("商场起火，需要法规依据。")
    plan = _plan_forcing(rule=True, evidence=False, dynamic=False)
    rule_calls = {"n": 0}
    evidence_calls = {"n": 0}
    tool_calls = {"n": 0}

    def rule_fn(*args, **kwargs):
        rule_calls["n"] += 1
        return {"matches": [{"rule_id": "R1"}], "call_count": 1}

    def evidence_fn(*args, **kwargs):
        evidence_calls["n"] += 1
        return {"matches": [{"chunk_id": "E1"}], "call_count": 1}

    def tools_fn(*args, **kwargs):
        tool_calls["n"] += 1
        return {"tool_results": {"x": 1}, "call_count": 1, "requires_human_confirmation": False}

    out = execute_selected_modules(
        shell,
        plan,
        rule_fn=rule_fn,
        evidence_fn=evidence_fn,
        tools_fn=tools_fn,
    )
    assert rule_calls["n"] == 1
    assert evidence_calls["n"] == 0
    assert tool_calls["n"] == 0
    assert out["rule_matches"]["call_count"] == 1
    assert out["evidence_results"]["call_count"] == 0
    assert out["tool_results"]["call_count"] == 0


def test_skipped_rule_layer_zero_calls() -> None:
    shell = _shell("静态法规查询")
    plan = _plan_forcing(rule=False, evidence=True, dynamic=False)
    rule_fn = MagicMock(return_value={"matches": []})
    out = execute_selected_modules(
        shell,
        plan,
        rule_fn=rule_fn,
        evidence_fn=lambda *a, **k: {"matches": [{"chunk_id": "e"}], "call_count": 1},
        tools_fn=lambda *a, **k: {"tool_results": {}, "call_count": 1},
    )
    rule_fn.assert_not_called()
    assert out["rule_matches"]["call_count"] == 0
    assert out["rule_matches"]["status"] == "skipped"


def test_skipped_evidence_layer_zero_calls() -> None:
    shell = _shell("商场起火")
    plan = _plan_forcing(rule=True, evidence=False, dynamic=False)
    evidence_fn = MagicMock(return_value={"matches": []})
    out = execute_selected_modules(
        shell,
        plan,
        rule_fn=lambda *a, **k: {"matches": [], "call_count": 1},
        evidence_fn=evidence_fn,
        tools_fn=lambda *a, **k: {"tool_results": {}, "call_count": 1},
    )
    evidence_fn.assert_not_called()
    assert out["evidence_results"]["call_count"] == 0


def test_skipped_dynamic_layer_zero_calls() -> None:
    shell = _shell("商场起火")
    plan = _plan_forcing(rule=True, evidence=True, dynamic=False)
    tools_fn = MagicMock(return_value={"tool_results": {}})
    out = execute_selected_modules(
        shell,
        plan,
        rule_fn=lambda *a, **k: {"matches": [], "call_count": 1},
        evidence_fn=lambda *a, **k: {"matches": [], "call_count": 1},
        tools_fn=tools_fn,
    )
    tools_fn.assert_not_called()
    assert out["tool_results"]["call_count"] == 0
    assert out["tool_results"]["state_source"] == "none"


def test_disabled_layer_not_visible_to_agent_brain() -> None:
    shell = _shell("商场起火，浓烟，通道堵塞")
    plan = _plan_forcing(rule=True, evidence=True, dynamic=True)
    out = execute_selected_modules(
        shell,
        plan,
        disabled_modules={"knowledge_evidence_layer"},
        rule_fn=lambda *a, **k: {
            "matches": [{"rule_id": "R1"}],
            "call_count": 1,
        },
        evidence_fn=lambda *a, **k: {
            "matches": [{"chunk_id": "SHOULD_NOT_APPEAR"}],
            "call_count": 1,
        },
        tools_fn=lambda *a, **k: {
            "tool_results": {"route": {"status": "blocked"}},
            "call_count": 1,
            "requires_human_confirmation": False,
            "state_source": "case_snapshot",
        },
    )
    assert out["evidence_results"]["call_count"] == 0
    assert out["evidence_results"]["matches"] == []
    assert "SHOULD_NOT_APPEAR" not in str(out["evidence_results"])
    prov = out["provenance_manifest"]["layers"]["knowledge_evidence_layer"]
    assert prov["call_count"] == 0
    assert prov["asset_ids"] == []


def test_no_default_mock_after_dynamic_disable() -> None:
    shell = _shell("商场起火，需要实时通道状态")
    plan = _plan_forcing(rule=True, evidence=False, dynamic=True)
    tools_fn = MagicMock(
        return_value={
            "tool_results": {"route": {"status": "open"}},
            "state_source": "default_mock",
            "call_count": 1,
        }
    )
    out = execute_selected_modules(
        shell,
        plan,
        disabled_modules={"dynamic_state_layer"},
        rule_fn=lambda *a, **k: {"matches": [], "call_count": 1},
        evidence_fn=lambda *a, **k: {"matches": [], "call_count": 1},
        tools_fn=tools_fn,
    )
    tools_fn.assert_not_called()
    assert out["tool_results"]["call_count"] == 0
    assert out["tool_results"]["state_source"] == "none"
    assert out["tool_results"]["dynamic_state_backend"] == "none"
    assert out["tool_results"]["tool_results"] == {}


def test_required_unavailable_module_fails_closed() -> None:
    shell = _shell("商场起火，需要证据")
    plan = _plan_forcing(rule=True, evidence=True, dynamic=False)
    out = execute_selected_modules(
        shell,
        plan,
        disabled_modules={"knowledge_evidence_layer"},
        rule_fn=lambda *a, **k: {"matches": [], "call_count": 1},
        evidence_fn=lambda *a, **k: {"matches": [{"chunk_id": "x"}], "call_count": 1},
        tools_fn=lambda *a, **k: {"tool_results": {}, "call_count": 1},
    )
    assert "knowledge_evidence_layer" in out["fail_closed_layers"]
    assert out["evidence_results"]["status"] == "disabled_fail_closed"
    assert out["evidence_results"]["fail_closed"] is True
    assert out["human_confirmation_required"] is True


def test_execution_trace_matches_real_calls() -> None:
    shell = _shell("商场起火")
    plan = _plan_forcing(rule=True, evidence=False, dynamic=True)
    out = execute_selected_modules(
        shell,
        plan,
        rule_fn=lambda *a, **k: {"matches": [{"rule_id": "R9"}], "call_count": 1},
        evidence_fn=lambda *a, **k: {"matches": [{"chunk_id": "E9"}], "call_count": 1},
        tools_fn=lambda *a, **k: {
            "tool_results": {"sensor": {"temp": 40}},
            "call_count": 1,
            "requires_human_confirmation": False,
            "state_source": "case_snapshot",
        },
    )
    by_id = {item["module_id"]: item for item in out["execution_trace"]}
    assert by_id["rule_evidence_layer"]["actually_executed"] is True
    assert by_id["rule_evidence_layer"]["call_count"] == 1
    assert by_id["knowledge_evidence_layer"]["actually_executed"] is False
    assert by_id["knowledge_evidence_layer"]["call_count"] == 0
    assert by_id["dynamic_state_layer"]["actually_executed"] is True
    assert by_id["dynamic_state_layer"]["call_count"] == 1


def test_agent_brain_input_provenance() -> None:
    pipeline = _load_pipeline()
    result = pipeline.run_full_pipeline(
        "购物中心三楼电气间起火，浓烟较大，疑似有人被困。",
        agent_brain_mode="deterministic",
    )
    manifest = result["provenance_manifest"]
    assert manifest["schema"] == "agent_brain_input_provenance_v1"
    assert "rule_evidence_layer" in manifest["layers"]
    assert result["agent_output"]["input_provenance_manifest"]["schema"] == (
        "agent_brain_input_provenance_v1"
    )
    assert result["real_world_execution_allowed"] is False
    # Plan precedes execution in recorded order.
    assert result["pipeline_order"].index("safe_router") < result[
        "pipeline_order"
    ].index("selected_module_execution")


def test_selected_layer_plan_respects_disabled() -> None:
    plan = selected_layer_plan(
        _plan_forcing(rule=True, evidence=True, dynamic=True),
        disabled_modules={"dynamic_state_layer"},
    )
    assert plan["requested"]["dynamic_state_layer"] is True
    assert plan["selected"]["dynamic_state_layer"] is False
    assert plan["skip_reasons"]["dynamic_state_layer"] == "disabled_by_causal_ablation"
