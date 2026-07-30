from __future__ import annotations

from copy import deepcopy

from adjudicate_annotations import apply_resolutions, build_disagreement_template
from test_agreement_metrics import ALIASES, annotation


def test_only_disagreements_are_adjudicated_and_sources_are_immutable() -> None:
    left = [annotation("A202607-001", "NO_OP"), annotation("A202607-002", "LOCAL_REPAIR")]
    right = [annotation("B202607-001", "NO_OP"), annotation("B202607-002", "GLOBAL_REPLAN")]
    before_left = deepcopy(left)
    before_right = deepcopy(right)
    templates = build_disagreement_template(left, right, ALIASES)
    assert len(templates) == 1
    assert templates[0]["differing_fields"] == ["mode_label"]
    resolution = deepcopy(templates[0])
    resolution["adjudicated"]["mode_label"] = "GLOBAL_REPLAN"
    resolution["reason_codes"]["mode_label"] = "GUIDELINE_CLARIFICATION"
    resolution["reason_notes"]["mode_label"] = "The coupled segment requires replanning."
    adjudicated, log = apply_resolutions(templates, [resolution])
    assert len(adjudicated) == len(log) == 1
    assert log[0]["reason_code"] == "GUIDELINE_CLARIFICATION"
    assert left == before_left
    assert right == before_right
