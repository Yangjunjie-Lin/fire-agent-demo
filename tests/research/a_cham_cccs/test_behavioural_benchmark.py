from benchmarks.a_cham_cccs_v1.runners.run import run_config


def test_behavioural_small_is_source_oracle_gold_blind_and_zero_tolerance():
    result = run_config(
        "behavioural_small",
        ("A-CHAM-CCCS-CART", "A-CHAM-CCCS-Context-Testing-Oracle"),
    )
    assert result["instance_count"] >= 50
    assert result["mismatch_count"] == 0
    assert all(row["agreement"] for row in result["rows"])
