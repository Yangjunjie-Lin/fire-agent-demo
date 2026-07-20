from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.runtime.stages.context.evidence.retrieval.embeddings import MockEmbeddingProvider


def test_deterministic_pipeline_seed_is_explicitly_not_applicable():
    left = run_full_pipeline("Small contained fire.", experiment_seed=1)
    right = run_full_pipeline("Small contained fire.", experiment_seed=2)
    assert left["seed_context"] == {"deterministic": True, "experiment_seed": None, "seed_status": "not_applicable"}
    assert right["seed_context"] == left["seed_context"]
    assert (left["risk_assessment"]["risk_level"], left["escp_result"]["selected_plan_id"]) == (right["risk_assessment"]["risk_level"], right["escp_result"]["selected_plan_id"])


def test_mock_provider_same_seed_repeats_and_different_seed_changes_legally():
    one = MockEmbeddingProvider(seed=7).embed(["power isolation"])
    same = MockEmbeddingProvider(seed=7).embed(["power isolation"])
    other = MockEmbeddingProvider(seed=8).embed(["power isolation"])
    assert one == same
    assert one != other
    assert len(one[0]) == len(other[0]) == 32
