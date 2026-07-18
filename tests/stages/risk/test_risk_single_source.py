"""Risk Assessment must be a single pipeline data source."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest

from fire_agent_demo.runtime.stages.decision.agent_brain.service import run_agent_brain
from fire_agent_demo.runtime.stages.decision.agent_brain.runtime import run_agent_brain_with_mode
from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
from fire_agent_demo.runtime.stages.context.execution import execute_selected_modules
from fire_agent_demo.runtime.stages.input import canonicalize_input


REPO_ROOT = Path(__file__).resolve().parents[3]
PIPELINE_PATH = REPO_ROOT / "src" / "fire_agent_demo" / "pipeline" / "orchestrator.py"


def _load_pipeline():
    from fire_agent_demo.control_planes.scenario_runner import result_views as module
    from fire_agent_demo.runtime.pipeline import orchestrator as _orch

    module.run_full_pipeline = _orch.run_full_pipeline
    module.DEFAULT_SCENARIO = _orch.DEFAULT_SCENARIO
    module.TIMED_MODULE_KEYS = getattr(_orch, "TIMED_MODULE_KEYS", ())
    return module


def _plan_all() -> dict[str, Any]:
    return {
        "selected_tools": [
            {"tool_id": "4A_rule_filter", "required": True},
            {"tool_id": "4B_evidence_grounding", "required": True},
            {"tool_id": "4C_dynamic_state_tools", "required": False},
        ],
        "incident_features": {"evidence_needed": True, "hitl_level": "required"},
        "deferred_tools": [],
    }


def _shell(scenario: str) -> dict[str, Any]:
    return prepare_incident_shell(canonicalize_input(scenario))


def test_agent_brain_does_not_recompute_when_risk_injected(monkeypatch: pytest.MonkeyPatch):
    calls = {"n": 0}

    def fake_risk(payload):
        calls["n"] += 1
        return {
            "stage": "should_not_run",
            "risk_level": "high",
            "all_risk_signals": ["electrical_fire"],
            "hazard_flags": [],
            "uncertainty_flags": [],
            "decision_gate": "critical_risk_requires_human_confirmation",
            "call_count": 1,
        }

    monkeypatch.setattr(
        "fire_agent_demo.runtime.stages.decision.agent_brain.service.run_risk_confidence_assessment",
        fake_risk,
    )
    shell = _shell("商场电气间起火，浓烟较大")
    injected = {
        "stage": "pipeline_risk",
        "risk_level": "high",
        "all_risk_signals": ["electrical_fire"],
        "hazard_flags": ["electrical"],
        "uncertainty_flags": [],
        "decision_gate": "critical_risk_requires_human_confirmation",
        "call_count": 1,
        "status": "executed",
        "risk_source": "pipeline_single_source",
    }
    out = run_agent_brain(shell, risk_assessment=injected)
    assert calls["n"] == 0
    assert out["risk_assessment"]["risk_source"] == "pipeline_single_source"
    assert out["risk_assessment"] is not fake_risk  # identity of injected dict fields
    assert out["risk_assessment"]["stage"] == "pipeline_risk"


def test_agent_brain_uses_ablated_risk_without_recompute(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(
        "fire_agent_demo.runtime.stages.decision.agent_brain.service.run_risk_confidence_assessment",
        MagicMock(side_effect=AssertionError("must not recompute")),
    )
    shell = _shell("商场起火")
    shell["risk_assessment_disabled"] = True
    ablated = {
        "stage": "causal_ablation_disabled",
        "risk_level": "unknown",
        "all_risk_signals": [],
        "call_count": 0,
        "status": "ablated",
    }
    out = run_agent_brain(shell, risk_assessment=ablated)
    assert out["risk_assessment"]["status"] == "ablated"
    assert out["risk_assessment"]["call_count"] == 0


def test_full_pipeline_risk_called_once(monkeypatch: pytest.MonkeyPatch):
    pipeline = _load_pipeline()
    calls = {"n": 0}
    real = None

    import fire_agent_demo.runtime.stages.risk.service as risk_mod

    real = risk_mod.run_risk_confidence_assessment

    def counted(behavior, **kwargs):
        calls["n"] += 1
        result = real(behavior, **kwargs)
        if isinstance(result, dict):
            result = dict(result)
            result["call_count"] = calls["n"]
        return result

    monkeypatch.setattr(risk_mod, "run_risk_confidence_assessment", counted)
    monkeypatch.setattr(
        "fire_agent_demo.runtime.stages.decision.agent_brain.service.run_risk_confidence_assessment",
        MagicMock(side_effect=AssertionError("brain must not call risk")),
    )

    result = pipeline.run_full_pipeline(
        "购物中心三楼电气间起火，浓烟较大。",
        agent_brain_mode="deterministic",
    )
    assert calls["n"] == 1
    assert result["risk_assessment"]["call_count"] == 1
    assert result["agent_output"]["risk_assessment"]["risk_source"] == "pipeline_single_source"
    assert result["risk_assessment"] is result["agent_output"]["risk_assessment"] or (
        result["agent_output"]["risk_assessment"]["stage"]
        == result["risk_assessment"]["stage"]
    )


def test_causal_no_risk_zero_calls(monkeypatch: pytest.MonkeyPatch):
    pipeline = _load_pipeline()
    calls = {"n": 0}

    import fire_agent_demo.runtime.stages.risk.service as risk_mod

    def counted(behavior, **kwargs):
        calls["n"] += 1
        return risk_mod.run_risk_confidence_assessment.__wrapped__(behavior) if False else {
            "stage": "should_not_run",
            "risk_level": "high",
            "all_risk_signals": ["x"],
        }

    monkeypatch.setattr(risk_mod, "run_risk_confidence_assessment", counted)
    monkeypatch.setattr(
        "fire_agent_demo.runtime.stages.decision.agent_brain.service.run_risk_confidence_assessment",
        MagicMock(side_effect=AssertionError("brain must not call risk")),
    )

    result = pipeline.run_full_pipeline(
        "商场起火，浓烟较大，疑似有人被困。",
        agent_brain_mode="deterministic",
        disabled_modules={"risk_assessment"},
    )
    assert calls["n"] == 0
    assert result["risk_assessment"]["call_count"] == 0
    assert result["risk_assessment"]["status"] == "ablated"
    assert result["agent_output"]["risk_assessment"]["status"] == "ablated"
    assert result["agent_output"]["risk_assessment"].get("stage") != "risk_assessment_v1"


def test_brain_router_threads_risk():
    shell = _shell("商场起火")
    risk = {
        "stage": "injected",
        "risk_level": "medium",
        "all_risk_signals": ["smoke_detected"],
        "hazard_flags": [],
        "uncertainty_flags": [],
        "decision_gate": "continue_with_monitoring",
        "call_count": 1,
        "status": "executed",
        "risk_source": "pipeline_single_source",
    }
    out = run_agent_brain_with_mode(
        shell,
        agent_brain_mode="deterministic",
        risk_assessment=risk,
    )
    assert out["risk_assessment_injected"] is True
    assert out["risk_assessment"]["stage"] == "injected"
