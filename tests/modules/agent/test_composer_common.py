from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.agent import composer_common
from fire_agent_demo.agent.composer_common import (
    ACTION_TITLE_ZH,
    BLOCKED_TITLE_ZH,
    FEATURE_TITLE_ZH,
    format_targets,
)
from fire_agent_demo.agent.final_response_composer import (
    ACTION_TITLE_ZH as FINAL_ACTION_TITLE_ZH,
    BLOCKED_TITLE_ZH as FINAL_BLOCKED_TITLE_ZH,
    FEATURE_TITLE_ZH as FINAL_FEATURE_TITLE_ZH,
    compose_final_response,
)
from fire_agent_demo.agent.response_composer import (
    ACTION_TITLE_ZH as RESPONSE_ACTION_TITLE_ZH,
    BLOCKED_TITLE_ZH as RESPONSE_BLOCKED_TITLE_ZH,
    FEATURE_TITLE_ZH as RESPONSE_FEATURE_TITLE_ZH,
    compose_response,
)


def test_action_title_keys_present() -> None:
    expected = {
        "ACT_ROUTE_AVOID_BLOCKED",
        "ACT_ROUTE_REFRESH_STALE",
        "ACT_RESCUE_PREPARE",
        "ACT_SMOKE_PROTECTION_CHECK",
        "ACT_ELECTRICAL_POWER_CHECK",
        "ACT_REFRESH_DYNAMIC_STATE",
    }
    assert expected.issubset(ACTION_TITLE_ZH.keys())


def test_blocked_title_keys_present() -> None:
    expected = {
        "BLOCK_USE_BLOCKED_ROUTE",
        "BLOCK_RELY_ON_STALE_ROUTE",
        "BLOCK_UNVERIFIED_WATER_SUPPRESSION",
        "BLOCK_ENTRY_WITHOUT_RESPIRATORY_PROTECTION",
    }
    assert expected.issubset(BLOCKED_TITLE_ZH.keys())


def test_feature_title_keys_present() -> None:
    expected = {
        "fire_detected",
        "smoke_detected",
        "trapped_people",
        "people_at_risk",
        "blocked_route",
        "electrical_risk",
        "dynamic_state_needed",
        "evidence_needed",
        "human_confirmation_required",
        "visual_requested",
        "building_plan_requested",
    }
    assert expected.issubset(FEATURE_TITLE_ZH.keys())


def test_format_targets_behavior() -> None:
    assert format_targets(None) == "未指定"
    assert format_targets([]) == "未指定"
    assert format_targets(["A"]) == "A"
    assert format_targets(["A", "B"]) == "A、B"
    assert format_targets("single") == "single"


def test_composers_importable_and_share_title_lookups() -> None:
    assert compose_response is not None
    assert compose_final_response is not None

    assert RESPONSE_ACTION_TITLE_ZH is ACTION_TITLE_ZH
    assert FINAL_ACTION_TITLE_ZH is ACTION_TITLE_ZH
    assert RESPONSE_BLOCKED_TITLE_ZH is BLOCKED_TITLE_ZH
    assert FINAL_BLOCKED_TITLE_ZH is BLOCKED_TITLE_ZH
    assert RESPONSE_FEATURE_TITLE_ZH is FEATURE_TITLE_ZH
    assert FINAL_FEATURE_TITLE_ZH is FEATURE_TITLE_ZH

    assert ACTION_TITLE_ZH["ACT_RESCUE_PREPARE"] == "准备搜救响应与医疗待命"
    assert BLOCKED_TITLE_ZH["BLOCK_USE_BLOCKED_ROUTE"] == (
        "禁止使用已确认堵塞的疏散通道"
    )
    assert FEATURE_TITLE_ZH["fire_detected"] == "火情识别"
    assert composer_common.as_list(["x"]) == ["x"]
