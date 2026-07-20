import json
from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.escp.case_metrics import evaluate_case_metrics
from fire_agent_demo.control_planes.evaluation.fireagent_bench.gold_adapter import GoldAdaptationError, adapt_gold


ROOT = Path(__file__).resolve().parents[2]


def first(split):
    return json.loads((ROOT / f"benchmarks/fireagent_bench_v1/cases/{split}.jsonl").read_text(encoding="utf-8").splitlines()[0])


def test_dev_seed_and_challenge_actual_schemas():
    dev, seed, challenge = (adapt_gold(first(name)) for name in ("dev", "seed_curated", "challenge"))
    assert dev["mandatory_action_ids"] == [] and dev["field_availability"]["mandatory_action_ids"] is False
    assert dev["field_status"]["mandatory_action_ids"] == "unavailable"
    assert "verify_power_isolation" in seed["mandatory_action_ids"]
    assert seed["required_evidence_topics"]
    assert challenge["blocked_action_ids"]


def test_legacy_schema_and_missing_gold_are_explicit():
    legacy = adapt_gold({"schema_version": "legacy", "mandatory_actions": ["ACT_ELECTRICAL_POWER_CHECK"], "requires_human_confirmation": True})
    assert legacy["mandatory_action_ids"] == ["verify_power_isolation"]
    assert legacy["hitl_required"] is True
    missing = adapt_gold({"case_id": "X", "gold": None})
    assert missing["unavailable_reason"] == "missing_gold"


def test_malformed_gold_fails_closed():
    with pytest.raises(GoldAdaptationError):
        adapt_gold({"gold": {"required_actions": "ACT_X"}})


def test_metric_denominator_zero_is_na_with_reason_not_zero_or_one():
    metrics = evaluate_case_metrics({"escp_result": {"selected_actions": [], "proof_carrying_supports": []}}, first("dev"))
    assert metrics["action_recall"]["value"] is None
    assert metrics["action_recall"]["applicable_count"] == 0
    assert metrics["action_recall"]["na_reason"] == "mandatory_action_ids_unavailable"


def test_seed_gold_produces_non_null_action_metric_when_prediction_exists():
    case = first("seed_curated")
    payload = {"escp_result": {"selected_actions": [{"action_id": "ACT_ELECTRICAL_POWER_CHECK"}], "proof_carrying_supports": []}}
    metrics = evaluate_case_metrics(payload, case)
    assert metrics["action_precision"]["value"] is not None
    assert metrics["action_recall"]["value"] is not None
