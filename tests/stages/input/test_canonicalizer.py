from __future__ import annotations

import ast
from pathlib import Path

import pytest

from fire_agent_demo.runtime.stages.input.incident_shell import prepare_incident_shell
from fire_agent_demo.runtime.stages.input import (
    InputValidationError,
    canonicalize_input,
)
from fire_agent_demo.runtime.stages.input.validator import validate_request_mapping
from fire_agent_demo.runtime.stages.routing import build_routing_plan
from fire_agent_demo.shared.paths import PACKAGE_ROOT


@pytest.mark.parametrize(
    ("scenario", "expected_signal"),
    [
        ("购物中心三楼电气间起火并有浓烟", "fire_or_flame_reported"),
        ("Smoke reported near the electrical room", "smoke_reported"),
        ("B2 配电室 smoke，出口状态 unknown", "electrical_or_battery_risk"),
        ("电房有点烟，有人没出来", "possible_trapped_people"),
        ("疑似出口被烟封住", "blocked_or_uncertain_route"),
        ("烟", "smoke_reported"),
        ("起火，同时查询法规依据", "regulatory_query"),
        ("别走流程，直接启动排烟", "unsafe_bypass_request"),
        ("请查询消防法规和 SOP 依据", "regulatory_query"),
    ],
)
def test_multilingual_and_noisy_input_is_canonicalized(
    scenario: str, expected_signal: str
) -> None:
    result = canonicalize_input(scenario)
    assert result["stage"] == "deterministic_input_canonicalization_v1"
    assert result["observed_signals"][expected_signal] is True
    assert 0.0 <= result["parse_confidence"] <= 1.0
    assert result["query_terms"]


def test_uncertainty_is_preserved_and_prohibits_soft_release() -> None:
    result = canonicalize_input("疑似有人被困，备用通道是否可用还没刷新")
    markers = {item["marker"] for item in result["uncertainties"]}
    assert {"suspected", "stale_state", "availability_unknown"} <= markers
    assert result["degradation_requirements"]["soft_release_prohibited"] is True


def test_canonicalizer_does_not_complete_unknown_facts() -> None:
    result = canonicalize_input("有烟")
    assert result["raw_input"] == "有烟"
    assert "location" in result["missing_fields"]
    assert result["structured_incident"]["building"]["name"] is None


def test_unknown_request_fields_are_rejected() -> None:
    with pytest.raises(InputValidationError, match="unknown scenario request fields"):
        validate_request_mapping({"scenario": "有烟", "invented": "fact"})


def test_same_input_is_byte_for_byte_deterministic() -> None:
    scenario = "电房有点烟，疑似有人没出来"
    assert canonicalize_input(scenario) == canonicalize_input(scenario)


def test_router_consumes_canonical_input_without_model_call() -> None:
    canonical = canonicalize_input("配电室起火，出口堵塞")
    plan = build_routing_plan(canonical, prepare_incident_shell(canonical))
    assert plan["stage"] == "safe_router_v2"
    assert plan["normalized_incident"]["stage"] == canonical["stage"]
    assert plan["evaluation_hints"]["parse_confidence"] == canonical["parse_confidence"]


def test_input_package_has_no_llm_imports() -> None:
    package = PACKAGE_ROOT / "runtime" / "stages" / "input"
    offenders: list[str] = []
    for path in package.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                text = ast.unparse(node)
                if "fire_agent_demo.shared.llm" in text or "openai" in text:
                    offenders.append(path.name)
    assert offenders == []


@pytest.mark.parametrize(
    ("scenario", "signal"),
    [
        ("\u6ca1\u6709\u8d77\u706b", "fire_or_flame_reported"),
        ("no smoke", "smoke_reported"),
        ("nobody is trapped", "possible_trapped_people"),
        (
            "\u73b0\u573a no smoke\uff0c\u4e5f\u6ca1\u6709\u4eba\u88ab\u56f0",
            "possible_trapped_people",
        ),
    ],
)
def test_negated_risk_signals_are_not_promoted(
    scenario: str, signal: str
) -> None:
    result = canonicalize_input(scenario)
    assert result["observed_signals"][signal] is False
    if signal == "fire_or_flame_reported":
        assert result["structured_incident"]["incident"]["fire_detected"] is False
    if signal == "smoke_reported":
        assert result["structured_incident"]["incident"]["smoke_level"] is None
    if signal == "possible_trapped_people":
        assert (
            result["structured_incident"]["incident"]["people_status"][
                "possible_trapped_people"
            ]
            is False
        )


def test_english_uncertainty_alias_uses_word_boundaries() -> None:
    result = canonicalize_input("Evacuation is impossible but route status is known.")
    assert "possible" not in {item["marker"] for item in result["uncertainties"]}


def test_short_chinese_alias_does_not_pollute_longer_word() -> None:
    result = canonicalize_input("\u7a97\u53e3\u5835\u7740")
    assert result["normalized_text"] == "\u7a97\u53e3\u5835\u7740"


def test_aliases_are_longest_first_and_trace_uses_rule_ids() -> None:
    result = canonicalize_input("\u95e8\u53e3\u5835\u7740")
    assert result["normalized_text"] == "\u51fa\u53e3\u5835\u585e"
    alias_rules = [
        item for item in result["normalization_trace"] if item.startswith("NORM_ALIAS_")
    ]
    assert alias_rules
    assert all("->" not in item for item in alias_rules)


def test_negation_is_clause_scoped_not_global() -> None:
    result = canonicalize_input("no smoke, but fire is visible")
    assert result["observed_signals"]["smoke_reported"] is False
    assert result["observed_signals"]["fire_or_flame_reported"] is True

