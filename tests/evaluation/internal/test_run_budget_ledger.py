"""RunBudgetLedger persists shared stage budgets for the internal plane."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.evaluation.internal._budget import RunBudgetLedger


def test_load_or_create_persists_and_reloads(tmp_path: Path) -> None:
    path = tmp_path / "run_budget_ledger.json"
    ledger = RunBudgetLedger.load_or_create(
        path, max_requests=20, max_total_tokens=200000
    )
    assert path.is_file()
    assert ledger.remaining_requests() == 20
    ledger.merge_stage(
        {
            "requests_sent": 5,
            "requests_completed": 4,
            "requests_failed": 1,
            "input_tokens": 1000,
            "output_tokens": 200,
            "reasoning_tokens": 50,
        }
    )
    reloaded = RunBudgetLedger.load_or_create(path)
    assert reloaded.requests_sent == 5
    assert reloaded.remaining_requests() == 15
    assert reloaded.remaining_tokens() == 200000 - 1200
    max_requests, max_tokens = reloaded.stage_limits()
    assert max_requests == 15
    assert max_tokens == 200000 - 1200


def test_stage_cannot_reset_to_full_budget(tmp_path: Path) -> None:
    path = tmp_path / "ledger.json"
    ledger = RunBudgetLedger.load_or_create(path, max_requests=10, max_total_tokens=1000)
    ledger.merge_stage({"requests_sent": 7, "input_tokens": 400, "output_tokens": 100})
    stage_requests, stage_tokens = ledger.stage_limits()
    assert stage_requests == 3
    assert stage_tokens == 500


def test_quota_stop_when_budget_exhausted(tmp_path: Path) -> None:
    path = tmp_path / "ledger.json"
    ledger = RunBudgetLedger.load_or_create(path, max_requests=2, max_total_tokens=100)
    ledger.merge_stage({"requests_sent": 2, "input_tokens": 40, "output_tokens": 10})
    assert ledger.quota_stop_triggered is True


def test_max_concurrency_must_remain_one() -> None:
    with pytest.raises(ValueError, match="max_concurrency"):
        RunBudgetLedger(max_concurrency=2)
