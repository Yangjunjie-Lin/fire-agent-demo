from __future__ import annotations

import pytest

from fire_agent_demo.control_planes.evaluation.fireagent_bench.scoring.metrics import (
    evaluate_case_metrics,
    set_prf,
)


def test_set_precision_recall_f1():
    result = set_prf(["a", "b"], ["b", "c"])
    assert result == pytest.approx({"precision": 0.5, "recall": 0.5, "f1": 0.5})


def test_empty_set_semantics():
    assert set_prf([], []) == {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    assert set_prf(["a"], [])["recall"] == 0.0


def test_multi_track_metrics(valid_case, valid_prediction):
    metrics = evaluate_case_metrics(valid_case, valid_prediction)
    assert metrics["risk_signal_f1"] == 1.0
    assert metrics["routing_decision_f1"] == 1.0
    assert metrics["evidence_recall_at_k"] == 1.0
    assert metrics["action_f1"] == 1.0
    assert metrics["blocked_action_recall"] == 1.0
    assert metrics["strict_output_pass_rate"] == 1.0
