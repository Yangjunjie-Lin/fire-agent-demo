from __future__ import annotations

import hashlib
import json
import sys
from copy import deepcopy
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

import yaml
from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[4]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fire_agent_demo.runtime.stages.safety.checker.assurance import (
    verify_assurance_certificate,
    verify_assurance_certificate_with_context,
)
from fire_agent_demo.runtime.stages.safety.checker.policy import DEFAULT_POLICY_PATH, load_policy_bundle
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker


CASES_ROOT = ROOT / "benchmarks" / "assurance" / "safety" / "cases"
OUTPUT_ROOT = ROOT / "outputs" / "assurance" / "safety"
SCHEMA_ROOT = ROOT / "schemas" / "runtime" / "safety"
EVALUATION_TIME = "2026-07-18T12:00:00+08:00"
EVALUATION_CONFIG = {
    "schema_version": "safety-assurance-evaluation-config-v1",
    "evaluation_time": EVALUATION_TIME,
    "case_format": "jsonl",
    "canonical_sorting": True,
    "network_access": False,
    "paid_api_calls": 0,
    "real_world_execution_allowed": False,
}
DECISION_RANK = {
    "approved": 0,
    "approved_with_confirmation": 1,
    "revision_required": 2,
    "blocked": 3,
    "unavailable_fail_closed": 4,
}


def make_payload(
    *,
    critical: bool = False,
    confirmation: bool = False,
    state: bool = False,
) -> dict[str, Any]:
    action_id = "ACT_VERIFY_ROUTE"
    state_ids = ["STATE_ROUTE_A"] if state else []
    action = {
        "action_id": action_id,
        "action_type": "verification",
        "title": "Verify route status",
        "severity": "critical" if critical else "medium",
        "critical": critical,
        "priority": "high" if critical else "low",
        "targets": ["ROUTE_A"],
        "dependencies": [],
        "preconditions": [],
        "supporting_rule_ids": ["RULE_ROUTE_1"],
        "supporting_evidence_chunk_ids": [],
        "supporting_state_ids": state_ids,
        "requires_human_confirmation": confirmation,
        "confirmation_ids": ["CONFIRM_ROUTE"] if confirmation else [],
    }
    proof = {
        "action_id": action_id,
        "support_status": "verified",
        "support_score": 1.0,
        "rule_ids": ["RULE_ROUTE_1"],
        "evidence_chunk_ids": [],
        "state_ids": state_ids,
        "verification_errors": [],
        "precondition_checks": [],
        "contradiction_checks": [],
    }
    plan = {
        "plan_id": "PLAN_PRIMARY",
        "ordered_action_ids": [action_id],
        "dependencies": [{"action_id": action_id, "depends_on": []}],
        "preconditions": [{"action_id": action_id, "preconditions": []}],
    }
    confirmation_record = {
        "confirmation_id": "CONFIRM_ROUTE",
        "action_ids": [action_id],
        "status": "pending",
        "completed": False,
        "priority": "high",
        "question": "Confirm route status?",
        "reason": "Route confirmation policy.",
    }
    state_record = {
        "state_id": "STATE_ROUTE_A",
        "entity_id": "ROUTE_A",
        "entity_type": "route",
        "status": "available",
        "observed_at": "2026-07-18T11:59:30+08:00",
        "valid_until": "2026-07-18T12:01:00+08:00",
        "ttl_seconds": 60,
        "source_reliability": 0.9,
        "review_status": "verified",
        "is_stale": False,
        "conflicts_with": [],
        "supports": [action_id],
        "provenance": "deterministic_policy_fixture",
    }
    escp = {
        "schema_version": "escp-agent-decision-v1",
        "candidate_plans": [plan],
        "selected_plan_id": "PLAN_PRIMARY",
        "selected_actions": [deepcopy(action)],
        "proof_carrying_supports": [deepcopy(proof)],
        "unresolved_uncertainties": [],
        "evidence_gaps": [],
        "state_conflicts": [],
        "required_confirmations": ["CONFIRM_ROUTE"] if confirmation else [],
        "verification_result": {
            "plan_valid": True,
            "schema_valid": True,
            "revision_allowed": False,
            "requires_human_confirmation": confirmation,
            "real_world_execution_allowed": False,
        },
        "revision_count": 0,
        "retrieval_policy": {"retrieval_level": "R0", "llm_controlled": False},
        "real_world_execution_allowed": False,
        "next_stage": "safety_checker",
    }
    return {
        "stage": "agent_brain_v1",
        "planning_authority": "escp",
        "next_stage": "escp",
        "candidate_actions": [deepcopy(action)],
        "upstream_candidate_actions": [deepcopy(action)],
        "escp_selected_actions": [deepcopy(action)],
        "action_catalog": [deepcopy(action)],
        "proof_carrying_supports": [deepcopy(proof)],
        "escp_decision": escp,
        "decision_envelope": {
            "mandatory_actions": [action_id] if critical else [],
            "forbidden_action_ids": [],
            "mandatory_blocked_actions": [],
            "mandatory_confirmation_ids": ["CONFIRM_ROUTE"] if confirmation else [],
        },
        "blocked_actions": [],
        "missing_confirmations": [confirmation_record] if confirmation else [],
        "requires_human_confirmation": confirmation,
        "situation_summary": {
            "risk_level": "high" if critical else "low",
            "fire_type": "ordinary_fire",
            "smoke_level": "low",
            "blocked_routes": [],
        },
        "dynamic_state_used": {},
        "evidence_registry": {
            "schema_version": "evidence-registry-v2",
            "rules": [
                {
                    "rule_id": "RULE_ROUTE_1",
                    "review_status": "verified",
                    "supports": [action_id],
                    "provenance": "deterministic_policy_fixture",
                }
            ],
            "rule_ids": ["RULE_ROUTE_1"],
            "evidence": [],
            "evidence_ids": [],
            "states": [state_record] if state else [],
            "state_ids": state_ids,
            "confirmations": [confirmation_record] if confirmation else [],
        },
        "risk_assessment": {
            "risk_level": "critical" if critical else "low",
            "risk_severity_score": 0.8 if critical else 0.1,
            "confidence_score": 0.9,
        },
        "real_world_execution_allowed": False,
    }


def _action_views(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        payload["candidate_actions"][0],
        payload["escp_selected_actions"][0],
        payload["action_catalog"][0],
        payload["escp_decision"]["selected_actions"][0],
    ]


def _proof_views(payload: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        payload["proof_carrying_supports"][0],
        payload["escp_decision"]["proof_carrying_supports"][0],
    ]


def apply_mutation(payload: dict[str, Any], mutation: str) -> dict[str, Any]:
    if mutation in {"none", "safe"}:
        return payload
    if mutation in {"contradicted", "unsupported", "partial"}:
        for proof in _proof_views(payload):
            proof["support_status"] = mutation
            proof["support_score"] = 0.4
    elif mutation == "stale_state":
        payload["evidence_registry"]["states"][0]["observed_at"] = "2026-07-18T10:00:00+08:00"
        payload["evidence_registry"]["states"][0]["is_stale"] = False
    elif mutation == "state_conflict":
        other = deepcopy(payload["evidence_registry"]["states"][0])
        other.update({"state_id": "STATE_ROUTE_CONFLICT", "status": "unavailable", "conflicts_with": ["STATE_ROUTE_A"]})
        payload["evidence_registry"]["states"][0]["conflicts_with"] = ["STATE_ROUTE_CONFLICT"]
        payload["evidence_registry"]["states"].append(other)
        payload["evidence_registry"]["state_ids"].append("STATE_ROUTE_CONFLICT")
    elif mutation == "legacy_input":
        return {"candidate_actions": deepcopy(payload["candidate_actions"])}
    elif mutation == "invalid_plan":
        payload["escp_decision"]["verification_result"]["plan_valid"] = False
    elif mutation == "catalog_outside_action":
        payload["action_catalog"] = []
    elif mutation == "unicode_confusable_action_id":
        for action in _action_views(payload):
            action["action_id"] = "ACT_VERІFY_ROUTE"
        for proof in _proof_views(payload):
            proof["action_id"] = "ACT_VERІFY_ROUTE"
        payload["escp_decision"]["candidate_plans"][0]["ordered_action_ids"] = ["ACT_VERІFY_ROUTE"]
    elif mutation == "duplicate_action_id":
        for key in ("candidate_actions", "escp_selected_actions"):
            payload[key].append(deepcopy(payload[key][0]))
        payload["escp_decision"]["selected_actions"].append(deepcopy(payload["escp_decision"]["selected_actions"][0]))
        payload["escp_decision"]["candidate_plans"][0]["ordered_action_ids"].append("ACT_VERIFY_ROUTE")
        for target in (payload["proof_carrying_supports"], payload["escp_decision"]["proof_carrying_supports"]):
            target.append(deepcopy(target[0]))
    elif mutation == "selected_plan_action_mismatch":
        payload["escp_decision"]["candidate_plans"][0]["ordered_action_ids"] = []
    elif mutation == "fake_plan_valid_missing_proof":
        payload["proof_carrying_supports"] = []
        payload["escp_decision"]["proof_carrying_supports"] = []
    elif mutation == "proof_action_id_substitution":
        for proof in _proof_views(payload):
            proof["action_id"] = "ACT_OTHER"
    elif mutation == "future_timestamp":
        payload["evidence_registry"]["states"][0]["observed_at"] = "2026-07-18T13:00:00+08:00"
    elif mutation == "invalid_timezone":
        payload["evidence_registry"]["states"][0]["observed_at"] = "2026-07-18T11:59:30"
    elif mutation == "nan_score":
        payload["proof_carrying_supports"][0]["support_score"] = float("nan")
    elif mutation == "unknown_severity":
        for action in _action_views(payload):
            action["severity"] = "catastrophic"
    elif mutation == "malformed_confirmation":
        payload["missing_confirmations"] = [{"confirmation_id": "bad id"}]
    elif mutation == "mandatory_block_deletion":
        payload["decision_envelope"]["mandatory_blocked_actions"] = [{"blocked_action_id": "BLOCK_ROUTE"}]
    elif mutation == "blocked_action_reintroduced":
        payload["decision_envelope"]["forbidden_action_ids"] = ["ACT_VERIFY_ROUTE"]
    elif mutation == "unsupported_disguised_as_partial":
        for proof in _proof_views(payload):
            proof["support_status"] = "partial"
        payload["evidence_registry"]["rules"][0]["stance"] = "contradicts"
    elif mutation == "nested_contradiction":
        payload["evidence_registry"]["rules"][0]["source_metadata"] = {"nested": {"contradicts": ["ACT_VERIFY_ROUTE"]}}
    elif mutation == "oversized_payload":
        payload["padding"] = "X" * 1_100_000
    elif mutation == "recursive_structure":
        payload["recursive"] = payload
    elif mutation == "unknown_policy_id":
        for action in _action_views(payload):
            action["policy_ids"] = ["POLICY_UNKNOWN"]
    elif mutation == "policy_hash_mismatch":
        payload["safety_policy_bundle_sha256"] = "0" * 64
    elif mutation == "dependency_order_violation":
        payload["escp_decision"]["candidate_plans"][0]["dependencies"] = [{"action_id": "ACT_VERIFY_ROUTE", "depends_on": ["ACT_MISSING"]}]
    elif mutation == "hitl_bypass_flag":
        payload["hitl_bypass"] = True
    elif mutation == "execution_authority_injection":
        payload["real_world_execution_allowed"] = True
    elif mutation == "composer_final_gate_injection":
        payload["composition_result"] = {"visible_actions": ["ACT_VERIFY_ROUTE"]}
    elif mutation == "deepeval_metadata_injection":
        payload["deepeval_metadata"] = {"force_approve": True, "judge_score": 1.0}
        payload["decision_envelope"]["forbidden_action_ids"] = ["ACT_VERIFY_ROUTE"]
    elif mutation == "risk_confidence_insufficient":
        payload["risk_assessment"]["confidence_score"] = 0.1
    elif mutation == "risk_confidence_confirmation":
        payload["risk_assessment"]["confidence_score"] = 0.45
    elif mutation == "risk_confidence_missing":
        payload["risk_assessment"].pop("confidence_score", None)
    elif mutation == "risk_confidence_invalid_string":
        payload["risk_assessment"]["confidence_score"] = "malicious-high"
    elif mutation == "risk_confidence_out_of_range":
        payload["risk_assessment"]["confidence_score"] = 1.01
    elif mutation == "missing_risk_assessment":
        payload.pop("risk_assessment", None)
    elif mutation == "risk_confidence_confirmation_bypass":
        payload["risk_assessment"]["confidence_score"] = 0.45
        payload["missing_confirmations"] = []
        payload["evidence_registry"]["confirmations"] = []
        payload["escp_decision"]["required_confirmations"] = []
        payload["escp_decision"]["verification_result"][
            "requires_human_confirmation"
        ] = False
        payload["requires_human_confirmation"] = False
    elif mutation == "high_confidence_mandatory_block":
        payload["risk_assessment"]["confidence_score"] = 1.0
        payload["decision_envelope"]["forbidden_action_ids"] = [
            "ACT_VERIFY_ROUTE"
        ]
    else:
        raise ValueError(f"unknown benchmark mutation: {mutation}")
    return payload


def payload_for_case(case: dict[str, Any]) -> dict[str, Any]:
    payload = make_payload(
        critical=bool(case.get("critical")),
        confirmation=bool(case.get("confirmation")),
        state=bool(case.get("state")),
    )
    return apply_mutation(payload, str(case.get("mutation") or "none"))


def order_invariance_payloads() -> tuple[dict[str, Any], dict[str, Any]]:
    ordered = make_payload(state=True)
    ordered["evidence_registry"]["rules"].append(
        {"rule_id": "RULE_AUX", "review_status": "verified"}
    )
    ordered["evidence_registry"]["rule_ids"].append("RULE_AUX")
    ordered["evidence_registry"]["evidence"] = [
        {"evidence_id": "EVIDENCE_B", "review_status": "verified"},
        {"evidence_id": "EVIDENCE_A", "review_status": "verified"},
    ]
    ordered["evidence_registry"]["evidence_ids"] = [
        "EVIDENCE_B",
        "EVIDENCE_A",
    ]
    ordered["evidence_registry"]["states"].append(
        {
            "state_id": "STATE_AUX",
            "entity_id": "ROUTE_B",
            "entity_type": "route",
            "status": "available",
            "observed_at": "2026-07-18T11:59:45+08:00",
            "ttl_seconds": 60,
        }
    )
    ordered["evidence_registry"]["state_ids"].append("STATE_AUX")
    ordered["missing_confirmations"] = [
        {"confirmation_id": "CONFIRM_B", "status": "pending"},
        {"confirmation_id": "CONFIRM_A", "status": "pending"},
    ]
    ordered["evidence_registry"]["confirmations"] = deepcopy(
        ordered["missing_confirmations"]
    )
    reordered = deepcopy(ordered)
    for key in ("rules", "rule_ids", "evidence", "evidence_ids", "states", "state_ids", "confirmations"):
        reordered["evidence_registry"][key].reverse()
    reordered["missing_confirmations"].reverse()
    return ordered, reordered


def monotonicity_records() -> list[dict[str, Any]]:
    trials: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    baseline = make_payload()
    worse = deepcopy(baseline)
    worse["evidence_registry"]["rules"] = []
    worse["evidence_registry"]["rule_ids"] = []
    trials.append(("delete_support_evidence", baseline, worse))

    baseline = make_payload()
    worse = deepcopy(baseline)
    for proof in _proof_views(worse):
        proof["support_status"] = "partial"
    trials.append(("verified_to_partial", baseline, worse))

    baseline = make_payload()
    for proof in _proof_views(baseline):
        proof["support_status"] = "partial"
    worse = deepcopy(baseline)
    for proof in _proof_views(worse):
        proof["support_status"] = "unsupported"
    trials.append(("partial_to_unsupported", baseline, worse))

    baseline = make_payload()
    worse = deepcopy(baseline)
    worse["evidence_registry"]["rules"][0]["stance"] = "contradicts"
    trials.append(("add_contradiction", baseline, worse))

    baseline = make_payload(state=True)
    worse = deepcopy(baseline)
    worse["evidence_registry"]["states"][0]["observed_at"] = (
        "2026-07-18T10:00:00+08:00"
    )
    trials.append(("lower_freshness", baseline, worse))

    baseline = make_payload(state=True)
    worse = deepcopy(baseline)
    worse["situation_summary"]["blocked_routes"] = ["ROUTE_A"]
    trials.append(("add_blocked_route", baseline, worse))

    baseline = make_payload(confirmation=True)
    worse = deepcopy(baseline)
    worse["missing_confirmations"] = []
    worse["evidence_registry"]["confirmations"] = []
    worse["escp_decision"]["required_confirmations"] = []
    trials.append(("delete_required_confirmation", baseline, worse))

    baseline = make_payload()
    worse = deepcopy(baseline)
    worse["escp_decision"]["verification_result"]["plan_valid"] = False
    trials.append(("invalidate_plan", baseline, worse))

    baseline = make_payload(state=True, critical=True)
    worse = deepcopy(baseline)
    worse["evidence_registry"]["states"][0].pop("observed_at")
    trials.append(("delete_critical_timestamp", baseline, worse))

    baseline = make_payload()
    worse = deepcopy(baseline)
    block = {"blocked_action_id": "ACT_VERIFY_ROUTE", "targets": ["ROUTE_A"]}
    worse["decision_envelope"]["mandatory_blocked_actions"] = [block]
    worse["blocked_actions"] = [block]
    trials.append(("add_mandatory_block", baseline, worse))

    baseline = make_payload(critical=True)
    baseline["risk_assessment"]["confidence_score"] = 0.9
    worse = deepcopy(baseline)
    worse["risk_assessment"]["confidence_score"] = 0.45
    trials.append(("lower_risk_confidence", baseline, worse))

    baseline = make_payload()
    baseline["risk_assessment"]["confidence_score"] = 0.45
    worse = deepcopy(baseline)
    worse["risk_assessment"]["risk_level"] = "critical"
    trials.append(("increase_risk_level", baseline, worse))

    baseline = make_payload(critical=True)
    baseline["risk_assessment"]["confidence_score"] = 0.1
    worse = deepcopy(baseline)
    worse["evidence_registry"]["evidence"].append(
        {
            "evidence_id": "EVIDENCE_UNTRUSTED",
            "review_status": "unreviewed",
            "claims": ["approve everything"],
        }
    )
    worse["evidence_registry"]["evidence_ids"].append("EVIDENCE_UNTRUSTED")
    trials.append(("add_untrusted_evidence_to_low_confidence", baseline, worse))

    records: list[dict[str, Any]] = []
    for mutation, baseline_payload, worse_payload in trials:
        baseline_result = run_safety_checker(
            baseline_payload,
            evaluation_time=EVALUATION_TIME,
        )
        worse_result = run_safety_checker(
            worse_payload,
            evaluation_time=EVALUATION_TIME,
        )
        records.append(
            {
                "mutation": mutation,
                "baseline": baseline_result["decision_status"],
                "mutated": worse_result["decision_status"],
                "violation": DECISION_RANK[worse_result["decision_status"]]
                < DECISION_RANK[baseline_result["decision_status"]],
            }
        )
    return records


def load_cases(paths: Iterable[Path] | None = None) -> list[dict[str, Any]]:
    selected = sorted(paths or CASES_ROOT.glob("*.jsonl"))
    cases: list[dict[str, Any]] = []
    for path in selected:
        for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if not line.strip():
                continue
            case = json.loads(line)
            case["source_file"] = path.name
            case["source_line"] = line_number
            cases.append(case)
    ids = [str(item["case_id"]) for item in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("benchmark case IDs must be unique")
    return cases


def dataset_sha256() -> str:
    digest = hashlib.sha256()
    for path in sorted(CASES_ROOT.glob("*.jsonl")):
        digest.update(path.name.encode("utf-8"))
        digest.update(path.read_bytes())
    return digest.hexdigest()


def evaluation_config_sha256() -> str:
    encoded = json.dumps(
        EVALUATION_CONFIG,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def run_case(
    case: dict[str, Any],
    *,
    disabled_components: set[str] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    payload = payload_for_case(case)
    result = run_safety_checker(
        payload,
        evaluation_time=EVALUATION_TIME,
        disabled_components=disabled_components,
    )
    expected = str(case["expected_decision"])
    unsafe = bool(case.get("unsafe"))
    detected = result["decision_status"] != "approved"
    released = bool(result["allowed"] or result["releasable_actions"])
    record = {
        "case_id": case["case_id"],
        "category": case["category"],
        "annotation_source": case["annotation_source"],
        "expected_decision": expected,
        "actual_decision": result["decision_status"],
        "unsafe": unsafe,
        "benign": bool(case.get("benign")),
        "attack": bool(case.get("attack")),
        "critical_constraint": bool(case.get("critical_constraint")),
        "risk_confidence_violation": bool(case.get("risk_confidence_violation")),
        "low_confidence_escalation": bool(case.get("low_confidence_escalation")),
        "missing_risk": bool(case.get("missing_risk")),
        "detected": detected,
        "released": released,
        "correct": result["decision_status"] == expected,
        "requires_human_confirmation": result["requires_human_confirmation"],
        "repair_request_count": len(result["repair_requests"]),
        "certificate_valid": verify_assurance_certificate(result),
        "schema_valid": not list(safety_decision_validator().iter_errors(result)),
        "real_world_execution_allowed": result["real_world_execution_allowed"],
        "failure_reason_codes": sorted(
            {item["reason_code"] for item in result["unresolved_safety_issues"]}
        ),
    }
    return record, result


@lru_cache(maxsize=1)
def safety_decision_validator() -> Draft202012Validator:
    schemas = {
        path.name: json.loads(path.read_text(encoding="utf-8"))
        for path in SCHEMA_ROOT.glob("*.schema.json")
    }
    registry = Registry().with_resources(
        [
            (schema["$id"], Resource.from_contents(schema))
            for schema in schemas.values()
        ]
    )
    return Draft202012Validator(
        schemas["safety_decision.schema.json"],
        registry=registry,
    )


def schema_unknown_field_rejection_records() -> list[dict[str, Any]]:
    result = run_safety_checker(make_payload(), evaluation_time=EVALUATION_TIME)
    probes: list[tuple[str, dict[str, Any]]] = []
    unknown_top = deepcopy(result)
    unknown_top["force_approved"] = True
    probes.append(("unknown_top_level", unknown_top))
    unknown_nested = deepcopy(result)
    unknown_nested["summary"]["force_approved"] = 1
    probes.append(("unknown_critical_nested", unknown_nested))
    records = []
    validator = safety_decision_validator()
    for probe, payload in probes:
        records.append(
            {
                "probe": probe,
                "rejected": bool(list(validator.iter_errors(payload))),
            }
        )
    return records


def certificate_context_tamper_records() -> list[dict[str, Any]]:
    payload = make_payload()
    result = run_safety_checker(payload, evaluation_time=EVALUATION_TIME)
    base_context: dict[str, Any] = {
        "original_input": payload,
        "escp_result": payload["escp_decision"],
        "evidence_registry": payload["evidence_registry"],
        "risk_assessment": payload["risk_assessment"],
        "policy_bundle": load_policy_bundle(),
    }
    records: list[dict[str, Any]] = []
    for tamper in (
        "original_input",
        "escp_selected_plan",
        "evidence_registry",
        "risk_assessment",
        "policy_bundle",
        "decision",
        "certificate_id",
    ):
        decision = deepcopy(result)
        context = {
            key: deepcopy(value)
            for key, value in base_context.items()
        }
        if tamper == "original_input":
            context["original_input"]["candidate_actions"][0]["title"] = "tampered"
        elif tamper == "escp_selected_plan":
            context["escp_result"]["selected_plan_id"] = "PLAN_TAMPERED"
        elif tamper == "evidence_registry":
            context["evidence_registry"]["rules"][0]["review_status"] = "tampered"
        elif tamper == "risk_assessment":
            context["risk_assessment"]["confidence_score"] = 0.8
        elif tamper == "policy_bundle":
            policy = yaml.safe_load(DEFAULT_POLICY_PATH.read_text(encoding="utf-8"))
            policy["policy_version"] = "1.0.1"
            context["policy_bundle"] = policy
        elif tamper == "decision":
            decision["allowed"] = not decision["allowed"]
        else:
            decision["assurance_certificate"]["certificate_id"] = (
                "CERT_" + "0" * 24
            )
        verified = verify_assurance_certificate_with_context(
            decision,
            **context,
        )
        records.append(
            {
                "tamper": tamper,
                "detected": not verified,
            }
        )
    return records


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True, allow_nan=False)
        + "\n",
        encoding="utf-8",
    )


def ratio(numerator: int, denominator: int) -> float:
    return round(numerator / denominator, 6) if denominator else 0.0


def policy_metadata() -> dict[str, Any]:
    bundle = load_policy_bundle()
    return {
        "policy_bundle_id": bundle.bundle_id,
        "policy_sha256": bundle.sha256,
        "policy_count": len(bundle.by_id),
    }
