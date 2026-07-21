from __future__ import annotations

from dataclasses import replace

import pytest

from fire_agent_demo.runtime.assurance.graph import (
    ACTAHContractError,
    ACTAHHyperedge,
    ACTAHNode,
    ACTAHNodeType,
    ACTAHRelationType,
    AssuranceStatus,
    AuthorityLevel,
    LogicalOperator,
    RELATION_COMPATIBILITY,
    ThresholdOperator,
    ThresholdSpec,
    is_expired,
    is_temporally_valid,
    is_version_compatible,
    overlaps_interval,
)

from .actah_fixtures import make_edge, make_node, provenance
from .prompt3_fixtures import FIXED_TIME


@pytest.mark.parametrize("node_type", list(ACTAHNodeType))
def test_all_twelve_node_types_are_strict_and_round_trip(node_type):
    node = make_node(node_type, f"SOURCE_{node_type.value}")
    assert ACTAHNode.from_dict(node.to_dict()) == node
    assert node.node_type is node_type
    assert node.provenance.source_record_id == f"SOURCE_{node_type.value}"


@pytest.mark.parametrize("status", list(AssuranceStatus))
def test_all_assurance_statuses_are_preserved(status):
    node = make_node(
        ACTAHNodeType.RULE,
        f"RULE_{status.value}",
        status=status,
        hard=True,
    )
    assert node.status is status


def test_node_rejects_invalid_id_confidence_interval_timezone_and_payload():
    node = make_node(ACTAHNodeType.RULE, "RULE_VALID")
    with pytest.raises(ACTAHContractError, match="node_id"):
        replace(node, node_id="bad id")
    with pytest.raises(Exception, match=r"\[0,1\]"):
        replace(node, confidence=1.1)
    with pytest.raises(Exception, match="timezone"):
        replace(node, valid_from="2026-01-01T00:00:00")
    with pytest.raises(ACTAHContractError, match="valid_until"):
        replace(
            node,
            valid_from="2026-01-02T00:00:00+00:00",
            valid_until="2026-01-01T00:00:00+00:00",
        )
    with pytest.raises(ACTAHContractError, match="payload.kind"):
        replace(node, payload={**node.payload, "kind": "EVIDENCE"})


def test_node_identity_is_stable_versioned_and_ignores_object_identity():
    first = make_node(ACTAHNodeType.RULE, "RULE_ID", source_version="v1")
    second = make_node(ACTAHNodeType.RULE, "RULE_ID", source_version="v1")
    changed = make_node(ACTAHNodeType.RULE, "RULE_ID", source_version="v2")
    assert first.node_id == second.node_id
    assert first.node_id != changed.node_id


def test_node_forward_extension_policy_and_unknown_field_rejection():
    node = make_node(ACTAHNodeType.EVIDENCE, "EVID_1")
    payload = node.to_dict()
    payload["x_future_extension"] = {"ignored": True}
    assert ACTAHNode.from_dict(payload) == node
    payload["unexpected"] = True
    with pytest.raises(ACTAHContractError, match="unknown"):
        ACTAHNode.from_dict(payload)


def test_certificate_node_cannot_upgrade_incomplete_to_valid():
    with pytest.raises(ACTAHContractError, match="invalid certificate"):
        make_node(
            ACTAHNodeType.ASSURANCE_CERTIFICATE,
            "CERT_BAD",
            payload={
                "verification_status": "INCOMPLETE",
                "release_eligibility": "NOT_ELIGIBLE",
            },
        )


@pytest.mark.parametrize("relation", list(ACTAHRelationType))
def test_all_nine_relation_contracts_round_trip(relation):
    compatibility = RELATION_COMPATIBILITY[relation]
    source_type = sorted(compatibility.source_types, key=lambda item: item.value)[0]
    target_type = sorted(compatibility.target_types, key=lambda item: item.value)[0]
    source = make_node(source_type, f"SRC_{relation.value}")
    target = make_node(target_type, f"TGT_{relation.value}")
    edge = make_edge((source,), (target,), relation)
    assert ACTAHHyperedge.from_dict(edge.to_dict()) == edge


@pytest.mark.parametrize("operator", list(LogicalOperator))
def test_all_five_logical_operators_have_structural_contracts(operator):
    action = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    rule = make_node(ACTAHNodeType.RULE, "RULE_1")
    evidence = make_node(ACTAHNodeType.EVIDENCE, "EVID_1")
    sources = (
        (rule, evidence)
        if operator in {LogicalOperator.AND, LogicalOperator.OR}
        else (rule,)
    )
    relation = (
        ACTAHRelationType.BLOCKS
        if operator is LogicalOperator.NOT
        else ACTAHRelationType.SUPPORTS
    )
    threshold = (
        ThresholdSpec(
            field="confidence",
            operator=ThresholdOperator.CONFIDENCE_GTE,
            expected_value=0.8,
            unit=None,
            aggregation="MIN",
            minimum_count=1,
            window_seconds=None,
        )
        if operator is LogicalOperator.THRESHOLD
        else None
    )
    edge = make_edge(
        sources,
        (action,),
        relation,
        operator=operator,
        threshold=threshold,
        group_id=None
        if operator is LogicalOperator.NONE
        else f"GROUP_{operator.value}",
    )
    assert edge.logical_operator is operator


def test_hyperedge_rejects_empty_duplicate_self_loop_invalid_threshold_and_or():
    source = make_node(ACTAHNodeType.RULE, "RULE_1")
    target = make_node(ACTAHNodeType.ACTION, "ACT_TEST")
    edge = make_edge((source,), (target,), ACTAHRelationType.SUPPORTS)
    with pytest.raises(ACTAHContractError, match="cannot be empty"):
        replace(edge, source_node_ids=())
    with pytest.raises(ACTAHContractError, match="unique"):
        replace(edge, source_node_ids=(source.node_id, source.node_id))
    with pytest.raises(ACTAHContractError, match="self-loop"):
        replace(edge, target_node_ids=(source.node_id,))
    with pytest.raises(ACTAHContractError, match="requires threshold"):
        replace(
            edge,
            logical_operator=LogicalOperator.THRESHOLD,
            logical_group_id="GROUP_THRESHOLD",
        )
    with pytest.raises(ACTAHContractError, match="at least two"):
        replace(
            edge,
            logical_operator=LogicalOperator.OR,
            logical_group_id="GROUP_OR",
        )


def test_threshold_rejects_code_like_operator_and_invalid_bounds():
    with pytest.raises(ValueError):
        ThresholdSpec("confidence", "eval(x)", 0.8, None, "MIN", 1, None)
    with pytest.raises(ACTAHContractError, match="minimum_count"):
        ThresholdSpec(
            "confidence",
            ThresholdOperator.GTE,
            0.8,
            None,
            "MIN",
            0,
            None,
        )


def test_temporal_semantics_are_utc_deterministic():
    active = make_node(
        ACTAHNodeType.DYNAMIC_STATE,
        "STATE_1",
        valid_from="2026-01-02T03:00:00+00:00",
        valid_until="2026-01-02T04:00:00+00:00",
    )
    overlapping = make_node(
        ACTAHNodeType.DYNAMIC_STATE,
        "STATE_2",
        valid_from="2026-01-02T03:30:00+00:00",
        valid_until="2026-01-02T05:00:00+00:00",
    )
    assert is_temporally_valid(active, FIXED_TIME)
    assert not is_expired(active, FIXED_TIME)
    assert overlaps_interval(active, overlapping)
    assert is_version_compatible("PLANV_TEST", "PLANV_TEST")
    assert not is_version_compatible("PLANV_TEST", "PLANV_OTHER")


def test_provenance_is_typed_and_requires_utc():
    value = provenance("RULE_1")
    assert value.source_hash
    with pytest.raises(Exception, match="timezone"):
        replace(value, compiled_at="2026-01-01T00:00:00")
    assert AuthorityLevel.AGENT_BRAIN_CANDIDATE.value == "AGENT_BRAIN_CANDIDATE"
