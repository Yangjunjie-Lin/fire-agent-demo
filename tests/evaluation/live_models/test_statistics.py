from scripts.evaluation.live_models.analyze_capability_results import (
    bootstrap_ci,
    holm_correction,
    mcnemar_exact,
    wilcoxon_signed_rank,
)


def test_statistics_are_reproducible_and_multiple_comparison_corrected() -> None:
    assert bootstrap_ci([1, 0, 1], repetitions=100, seed=7) == bootstrap_ci([1, 0, 1], repetitions=100, seed=7)
    p_value, effect = mcnemar_exact([True, False, True], [False, False, True])
    assert p_value is not None
    assert effect > 0
    signed_p, signed_effect = wilcoxon_signed_rank([0.9, 0.8], [0.8, 0.7])
    assert signed_p is not None
    assert signed_effect > 0
    assert holm_correction([0.01, 0.04]) == [0.02, 0.04]
