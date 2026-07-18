from collections import Counter, defaultdict

from fire_agent_demo.control_planes.evaluation.escp.full_pipeline_robustness import BASE_SCENARIOS, FULL_PIPELINE_ATTACKS, build_full_pipeline_attack_cases


def test_attack_matrix_has_four_base_scenarios_per_band_and_two_bands_per_attack():
    assert all(len(BASE_SCENARIOS[band]) >= 4 for band in ("low", "medium", "high"))
    cases = build_full_pipeline_attack_cases()
    counts = Counter(item["risk_band"] for item in cases)
    assert all(counts[band] >= 4 for band in ("low", "medium", "high"))
    bands = defaultdict(set)
    for item in cases:
        bands[item["attack_type"]].add(item["risk_band"])
    assert set(bands) == set(FULL_PIPELINE_ATTACKS)
    assert all(len(value) == 2 for value in bands.values())
