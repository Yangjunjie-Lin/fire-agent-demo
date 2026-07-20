from fire_agent_demo.control_planes.evaluation.fireagent_bench.gold_adapter import adapt_gold


def case(track_tags, *, marker=None, required_actions=None):
    gold = {"required_actions": [] if required_actions is None else required_actions}
    if marker:
        gold["required_actions_annotation_status"] = marker
    return {"track_tags": track_tags, "source_type": "manual_case", "annotation": {"annotator_count": 1}, "gold": gold}


def test_present_empty_router_only_gold_is_unavailable():
    adapted = adapt_gold(case(["module_routing", "risk_understanding"]))
    assert adapted["field_status"]["mandatory_action_ids"] == "unavailable"
    assert adapted["field_availability"]["mandatory_action_ids"] is False


def test_explicit_none_and_unmapped_taxonomy_are_distinct():
    explicit = adapt_gold(case(["action_recommendation"], marker="explicit_none"))
    assert explicit["field_status"]["mandatory_action_ids"] == "explicit_none"
    assert explicit["field_availability"]["mandatory_action_ids"] is True
    unmapped = adapt_gold(case(["action_recommendation"], required_actions=["NOT_IN_TAXONOMY"]))
    assert unmapped["field_status"]["mandatory_action_ids"] == "unmapped_taxonomy"
    assert unmapped["field_availability"]["mandatory_action_ids"] is False
