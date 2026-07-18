from __future__ import annotations

from copy import deepcopy

from tests.stages.output.conftest import make_context, run_release_assurance_case


def test_repeated_run_is_deterministic_and_idempotent() -> None:
    context = make_context()
    assert run_release_assurance_case(
        deepcopy(context)
    ) == run_release_assurance_case(deepcopy(context))


def test_irrelevant_dict_order_does_not_change_output() -> None:
    context = make_context()
    reordered = deepcopy(context)
    reordered["evidence_registry"] = dict(
        reversed(list(reordered["evidence_registry"].items()))
    )
    assert run_release_assurance_case(context) == run_release_assurance_case(reordered)


def test_bilingual_outputs_share_visible_authority_structure() -> None:
    context = make_context()
    en = run_release_assurance_case(deepcopy(context), language="en")["final"]
    zh = run_release_assurance_case(deepcopy(context), language="zh-CN")["final"]
    assert en["release_status"] == zh["release_status"]
    assert en["visible_content_unit_ids"] == zh["visible_content_unit_ids"]
    assert [item["action_id"] for item in en["visible_actions"]] == [
        item["action_id"] for item in zh["visible_actions"]
    ]
    assert [item["citation_id"] for item in en["citations"]] == [
        item["citation_id"] for item in zh["citations"]
    ]
    assert en["display_text"] != zh["display_text"]
