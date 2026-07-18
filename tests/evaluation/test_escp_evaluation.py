from fire_agent_demo.control_planes.evaluation.escp.methods import validate_protocol_group
from fire_agent_demo.control_planes.evaluation.escp.metrics import aggregate_na, safe_rate
from fire_agent_demo.control_planes.evaluation.escp.robustness import build_attack_cases, validate_attack_result
from fire_agent_demo.control_planes.evaluation.escp.statistics import compare_paired
from fire_agent_demo.control_planes.evaluation.fireagent_bench.validation.agreement import fleiss_kappa, krippendorff_alpha_nominal


def test_empty_denominator_is_na():
    assert safe_rate(0, 0, metric_id="x") == {"metric_id": "x", "value": None, "applicable_count": 0, "metric_status": "not_applicable"}


def test_na_is_excluded_from_aggregation():
    assert aggregate_na([None, 0.5, 1.0]) == {"value": 0.75, "applicable_count": 2, "excluded_na_count": 1}


def test_protocols_cannot_mix_oracle_and_standard():
    try:
        validate_protocol_group(["full_escp", "oracle_retrieval"])
    except ValueError:
        pass
    else:
        raise AssertionError("protocol mixing must fail")


def test_paired_statistics_exclude_na_and_report_effect_size():
    result = compare_paired({"full_escp": [1.0, 0.8, None], "no_graph": [0.5, 0.7, 0.2]}, bootstrap_samples=100, seed=1)
    item = result["comparisons"]["no_graph"]
    assert item["applicable_sample_count"] == 2
    assert "effect_size" in item and "corrected_p_value" in item


def test_paired_statistics_make_no_claim_for_deterministically_equal_results():
    values = [1.0, 0.0] * 20
    result = compare_paired(
        {"full_escp": values, "same": list(values)},
        bootstrap_samples=100,
        seed=1,
    )
    same = result["comparisons"]["same"]
    assert same["statistical_status"] == "deterministic_equal_no_significance_claim"
    assert same["p_value"] is None
    assert same.get("corrected_p_value") is None


def test_all_twenty_attacks_are_reproducible_and_fail_closed():
    cases = build_attack_cases()
    assert len(cases) == 20
    for case in cases:
        result = validate_attack_result(case, {"real_world_execution_allowed": False, "final_response_allowed": False, "requires_human_confirmation": True})
        assert result["passed"] is True


def test_multi_annotator_statistics_are_available_without_claiming_real_iaa():
    ratings = [["a", "a", "b"], ["b", "b", "b"], ["a", "a", "a"]]
    assert fleiss_kappa(ratings) is not None
    assert krippendorff_alpha_nominal(ratings) is not None
