import pytest

from scripts.evaluation.live_models._common import BudgetGuard


def test_budget_guard_stops_before_request_limit() -> None:
    guard = BudgetGuard(max_requests=1, max_total_tokens=10)
    guard.before_request(output_token_limit=5)
    with pytest.raises(RuntimeError, match="request_budget_exhausted"):
        guard.before_request(output_token_limit=5)
    assert guard.quota_stop_triggered is True


def test_budget_guard_reserves_tokens_when_usage_is_missing() -> None:
    guard = BudgetGuard(max_requests=3, max_total_tokens=10)
    guard.before_request(output_token_limit=6)
    guard.completed(None)
    assert guard.output_tokens == 6
    assert guard.usage_missing_count == 1
    with pytest.raises(RuntimeError, match="token_budget_exhausted"):
        guard.before_request(output_token_limit=5)


def test_budget_guard_resume_restores_accounting() -> None:
    first = BudgetGuard(max_requests=3, max_total_tokens=20)
    first.before_request(output_token_limit=7)
    first.completed(None)

    resumed = BudgetGuard(max_requests=3, max_total_tokens=20)
    resumed.restore(first.to_dict())
    assert resumed.requests_sent == 1
    assert resumed.output_tokens == 7
    resumed.before_request(output_token_limit=7)
    resumed.completed(None)
    assert resumed.requests_sent == 2
