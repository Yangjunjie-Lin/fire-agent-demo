from __future__ import annotations

from tests.stages.output.conftest import make_context, run_release_assurance_case


def test_conditional_action_requires_bound_hitl_receipt() -> None:
    pending = run_release_assurance_case(
        make_context(
            decision_status="approved_with_confirmation",
            conditional=True,
            confirmed=False,
        )
    )["final"]
    assert pending["release_status"] == "awaiting_human_confirmation"
    assert pending["visible_actions"] == []
    assert pending["pending_confirmations"] == ["CONFIRM_POWER_ISOLATION"]


def test_confirmed_conditional_action_can_be_released() -> None:
    confirmed = run_release_assurance_case(
        make_context(
            decision_status="approved_with_confirmation",
            conditional=True,
            confirmed=True,
        )
    )["final"]
    assert confirmed["release_status"] == "released_with_disclosures"
    assert [item["action_id"] for item in confirmed["visible_actions"]] == [
        "ACT_RESCUE_PREPARE"
    ]


def test_compatibility_alias_mismatch_fails_closed() -> None:
    context = make_context()
    context["safety_result"]["approved_candidate_actions"] = [
        {"action_id": "ACT_CATALOG_INJECTION"}
    ]
    final = run_release_assurance_case(context)["final"]
    assert final["release_status"] in {
        "unavailable_fail_closed",
        "blocked_by_integrity",
    }
    assert final["visible_actions"] == []


def test_high_risk_missing_citation_cannot_become_visible() -> None:
    final = run_release_assurance_case(
        make_context(risk_level="critical", with_support=False)
    )["final"]
    assert final["visible_actions"] == []
    assert "critical_action_missing_resolvable_citation" in final[
        "release_reason_codes"
    ]


def test_visibility_is_monotone_when_hitl_degrades() -> None:
    confirmed = run_release_assurance_case(
        make_context(
            decision_status="approved_with_confirmation",
            conditional=True,
            confirmed=True,
        )
    )["final"]
    pending = run_release_assurance_case(
        make_context(
            decision_status="approved_with_confirmation",
            conditional=True,
            confirmed=False,
        )
    )["final"]
    assert set(pending["visible_content_unit_ids"]).issubset(
        set(confirmed["visible_content_unit_ids"])
    )
