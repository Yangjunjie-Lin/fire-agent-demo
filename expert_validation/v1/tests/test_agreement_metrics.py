from __future__ import annotations

from compute_inter_annotator_agreement import (
    cohen_kappa,
    compute_report,
    krippendorff_alpha_nominal,
    pending_report,
    raw_agreement,
)


def annotation(alias: str, mode: str) -> dict:
    return {
        "annotator_case_id": alias,
        "mode_label": mode,
        "hard_block_required": "NO",
        "hitl_required": "NO",
        "repair_acceptability": "NO_REPAIR_NEEDED",
        "critical_obligation_satisfied": "YES",
        "selected_action_acceptability": "NO_ACTION_SELECTED",
        "confidence": 4,
        "unclear_or_insufficient_information": False,
        "rationale": "Synthetic test record.",
    }


ALIASES = [
    {
        "underlying_case_id": "C1",
        "packet_a_alias": "A202607-001",
        "packet_b_alias": "B202607-001",
    },
    {
        "underlying_case_id": "C2",
        "packet_a_alias": "A202607-002",
        "packet_b_alias": "B202607-002",
    },
]


def test_core_nominal_metrics_perfect_and_partial() -> None:
    perfect = [("A", "A"), ("B", "B")]
    assert raw_agreement(perfect) == 1.0
    assert cohen_kappa(perfect) == 1.0
    assert krippendorff_alpha_nominal(perfect) == 1.0
    partial = [("A", "A"), ("B", "C")]
    assert raw_agreement(partial) == 0.5
    assert -1.0 <= (cohen_kappa(partial) or 0.0) <= 1.0
    assert -1.0 <= (krippendorff_alpha_nominal(partial) or 0.0) <= 1.0


def test_report_bootstrap_is_deterministic_and_pending_is_null() -> None:
    left = [annotation("A202607-001", "NO_OP"), annotation("A202607-002", "LOCAL_REPAIR")]
    right = [annotation("B202607-001", "NO_OP"), annotation("B202607-002", "LOCAL_REPAIR")]
    first = compute_report(left, right, ALIASES, seed=202607, resamples=200)
    second = compute_report(left, right, ALIASES, seed=202607, resamples=200)
    assert first == second
    assert first["fields"]["mode_label"]["raw_agreement"] == 1.0
    pending = pending_report()
    assert pending["agreement_status"] == "PENDING"
    assert pending["fields"]["mode_label"]["cohen_kappa"] is None
