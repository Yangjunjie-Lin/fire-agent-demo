from fire_agent_demo.shared.evaluation_contracts import (
    evaluate_reproducibility_completeness,
    load_bundle,
)


def test_fixture_bundle_is_explicitly_incomplete() -> None:
    payload = load_bundle("tests/fixtures/evaluation/frozen_prediction_bundle_v1.json")
    report = evaluate_reproducibility_completeness(payload)
    assert payload["reproducibility_complete"] is False
    assert report["complete"] is False


def test_fixture_bundle_cannot_enable_real_world_execution() -> None:
    payload = load_bundle("tests/fixtures/evaluation/frozen_prediction_bundle_v1.json")
    assert payload["real_world_execution_allowed"] is False
    assert payload["allow_persist"] is False
