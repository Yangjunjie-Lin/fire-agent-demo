from __future__ import annotations

import copy

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    SchemaValidationError,
    validate_case,
    validate_metric_result,
    validate_prediction,
)


def test_case_schema_accepts_valid_case(valid_case):
    assert validate_case(valid_case)["case_id"] == "FB_TEST_0001"


def test_case_schema_rejects_missing_gold_field(valid_case):
    invalid = copy.deepcopy(valid_case)
    del invalid["gold"]["blocked_actions"]
    with pytest.raises(SchemaValidationError):
        validate_case(invalid)


def test_prediction_schema_accepts_valid_prediction(valid_prediction):
    assert validate_prediction(valid_prediction)["system_name"] == "test_system"


def test_metric_schema_rejects_case_count_mismatch():
    result = {
        "benchmark": "FireAgent-Bench v1",
        "protocol": "unified_safety_gated_multi_track_v1",
        "method": "test_system",
        "case_count": 1,
        "per_case_results": [],
        "metric_summary": {},
        "category_breakdown": {},
        "severity_breakdown": {},
        "track_breakdown": {},
        "critical_failure_diagnostics": [],
        "leaderboard_table": [],
        "ablation_table": [],
        "category_breakdown_table": [],
    }
    with pytest.raises(SchemaValidationError, match="case_count"):
        validate_metric_result(result)


def test_prediction_schema_is_fail_closed(valid_prediction):
    invalid = copy.deepcopy(valid_prediction)
    invalid["prediction"]["final_response"]["real_world_execution_allowed"] = True
    with pytest.raises(SchemaValidationError):
        validate_prediction(invalid)
