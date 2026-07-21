"""Load human-authored dependency gold fixtures without compiler-derived labels."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ...adapters.existing_results import build_state_snapshot_from_current_state
from ...contracts import (
    NORMALIZED_RUNTIME_SCHEMA_VERSION,
    PLAN_VERSION_SCHEMA_VERSION_V2,
    NormalizedAssuranceRuntimeResult,
    PlanVersion,
)
from ...contracts.common import stable_hash, stable_record_hash
from ...contracts.plan import plan_hash_projection
from ..contracts import (
    EXPECTATION_SCHEMA_VERSION,
    DependencyExpectation,
    DependencySourceBundle,
)
from ..enums import SourceClassification
from ..extractors.common import candidate_time


GOLD_TIME = "2026-01-02T03:04:05+00:00"


@dataclass(frozen=True, slots=True)
class DependencyGoldCase:
    case_id: str
    domain: str
    description: str
    normalized_result: NormalizedAssuranceRuntimeResult
    plan_version: PlanVersion
    state_snapshot: Any
    source_bundle: DependencySourceBundle
    expected_dependencies: tuple[DependencyExpectation, ...]


def _plan(
    case_id: str,
    actions: list[dict[str, Any]],
    steps_input: list[dict[str, Any]],
    snapshot_id: str,
) -> PlanVersion:
    steps = []
    for index, item in enumerate(
        steps_input or [{"action_id": actions[0]["action_id"]}]
    ):
        steps.append(
            {
                "step_id": str(item.get("step_id") or f"STEP_{case_id}_{index}"),
                "ordinal": index,
                "step_index": index,
                "action_id": str(item["action_id"]),
                "status": str(item.get("status") or "PLANNED"),
                "predecessor_step_ids": list(item.get("predecessor_step_ids", [])),
                "dependency_step_ids": list(item.get("dependency_step_ids", [])),
                "source_candidate_id": str(
                    item.get("source_candidate_id") or item["action_id"]
                ),
                "rationale_reference": None,
            }
        )
    payload = {
        "plan_id": f"PLAN_{case_id}",
        "plan_version_id": f"PLANV_{case_id}",
        "version_number": 1,
        "parent_plan_version_id": None,
        "scene_id": f"SCENE_{case_id}",
        "incident_id": f"INCIDENT_{case_id}",
        "based_on_snapshot_id": snapshot_id,
        "trigger_event_ids": [],
        "planning_mode": "INITIAL",
        "plan_steps": steps,
        "completed_step_ids": [
            item["step_id"] for item in steps if item["status"] == "COMPLETED"
        ],
        "candidate_source": "human_authored_dependency_gold",
        "agent_brain_trace_id": None,
        "escp_result_id": f"ESCP_{case_id}",
        "verification_status": "VERIFIED",
        "release_status": "UNKNOWN",
        "plan_hash": "",
        "real_world_execution_allowed": False,
        "schema_version": PLAN_VERSION_SCHEMA_VERSION_V2,
        "created_at": GOLD_TIME,
        "updated_at": GOLD_TIME,
        "source": "dependency_gold_fixture",
        "provenance": {
            "resource_bundle_version": None,
            "policy_bundle_version": None,
            "verifier_versions": {},
        },
        "metadata": {},
    }
    payload["plan_hash"] = stable_record_hash(plan_hash_projection(payload))
    return PlanVersion(**payload)


def _normalized(
    case_id: str, case: dict[str, Any], plan: PlanVersion, snapshot: Any
) -> NormalizedAssuranceRuntimeResult:
    actions = case["actions"]
    expected_categories = sorted(
        {str(item["dependency_type"]) for item in case.get("expected", [])}
    )
    return NormalizedAssuranceRuntimeResult(
        scene_id=plan.scene_id,
        incident_id=plan.incident_id,
        trace_id=f"TRACE_{case_id}",
        run_id=f"RUN_{case_id}",
        state_snapshot=snapshot.to_dict(),
        selected_plan={"plan_id": plan.plan_id},
        plan_steps=list(plan.plan_steps),
        completed_step_ids=list(plan.completed_step_ids),
        action_catalog=actions,
        action_supports=[],
        action_preconditions=[
            {
                "action_id": item["action_id"],
                "preconditions": item.get("preconditions", []),
            }
            for item in actions
        ],
        action_ordering=[],
        mandatory_actions=list(case.get("mandatory_actions", [])),
        forbidden_actions=list(case.get("forbidden_actions", [])),
        blocked_actions=list(case.get("blocked_actions", [])),
        escp_verification={"plan_valid": True},
        safety_verification={},
        hitl_requirements=list(case.get("hitl_requirements", [])),
        hitl_receipts=list(case.get("hitl_receipts", [])),
        final_gate_result={},
        resource_bundle_version=None,
        policy_bundle_version=None,
        verifier_versions={},
        source_artifacts={"action_catalog_hash": stable_hash(actions)},
        expected_dependency_categories=expected_categories,
        normalization_status="COMPLETE",
        normalization_warnings=[],
        normalization_errors=[],
        schema_version=NORMALIZED_RUNTIME_SCHEMA_VERSION,
        created_at=GOLD_TIME,
        updated_at=GOLD_TIME,
        source="dependency_gold_fixture",
        provenance={"annotation_source": "human_authored_json"},
        metadata={},
        real_world_execution_allowed=False,
    )


def _expectations(
    case: dict[str, Any], plan: PlanVersion, snapshot_id: str
) -> tuple[DependencyExpectation, ...]:
    steps = list(plan.plan_steps)
    result = []
    for index, item in enumerate(case.get("expected", [])):
        action_id = item.get("action_id")
        step_id = item.get("plan_step_id")
        if step_id is None and action_id:
            occurrence = int(item.get("action_occurrence", 0))
            action_steps = [step for step in steps if step["action_id"] == action_id]
            if occurrence < len(action_steps):
                step_id = action_steps[occurrence]["step_id"]
        valid_from, _ = candidate_time(item.get("valid_from"))
        valid_until, _ = candidate_time(item.get("valid_until"))
        core = {
            "plan_step_id": step_id,
            "action_id": action_id,
            "dependency_type": item["dependency_type"],
            "dependency_source_id": item["dependency_source_id"],
            "source_version": item.get("source_version"),
            "relation_type": item["relation_type"],
            "logical_group_key": item.get("logical_group_key"),
            "logical_operator": item.get("logical_operator", "NONE"),
            "snapshot_id": snapshot_id
            if item.get("snapshot_bound")
            else item.get("snapshot_id"),
            "valid_from": valid_from,
            "valid_until": valid_until,
        }
        result.append(
            DependencyExpectation(
                expectation_id=str(
                    item.get("expectation_id") or f"GOLD_{case['case_id']}_{index}"
                ),
                expected_status=item.get("expected_status", "VALID"),
                expected_temporal_status=item.get("expected_temporal_status", "VALID"),
                expected_authority_classification=item.get(
                    "expected_authority_classification",
                    SourceClassification.AUTHORITATIVE.value,
                ),
                is_critical=bool(item.get("is_critical")),
                is_hard_blocker=bool(item.get("is_hard_blocker")),
                source_basis="human_authored_gold",
                schema_version=EXPECTATION_SCHEMA_VERSION,
                **core,
            )
        )
    return tuple(result)


def _case(payload: dict[str, Any], domain: str) -> DependencyGoldCase:
    case_id = str(payload["case_id"])
    snapshot_id = f"SNP_{case_id}"
    states = list(payload.get("states", []))
    current_state = {
        str(item.get("entity_id") or item.get("state_id")): item for item in states
    }
    snapshot = build_state_snapshot_from_current_state(
        current_state,
        scene_id=f"SCENE_{case_id}",
        incident_id=f"INCIDENT_{case_id}",
        snapshot_version=1,
        captured_at=GOLD_TIME,
        source_versions={
            str(item.get("entity_id") or item.get("state_id")): str(
                item.get("source_version") or "UNKNOWN"
            )
            for item in states
        },
        completeness_status="COMPLETE",
        confidence_summary={},
        conflict_summary={
            str(item.get("entity_id") or item.get("state_id")): True
            for item in states
            if item.get("unresolved_conflict") or item.get("conflicts_with")
        },
        freshness_summary={
            str(item.get("entity_id") or item.get("state_id")): "stale"
            if item.get("is_stale")
            else "fresh"
            for item in states
        },
        snapshot_id=snapshot_id,
        source="dependency_gold_fixture",
        provenance={"annotation_source": "human_authored_json"},
    )
    plan = _plan(
        case_id, payload["actions"], list(payload.get("steps", [])), snapshot_id
    )
    normalized = _normalized(case_id, payload, plan, snapshot)
    normalized_states = []
    for state in states:
        record = dict(state)
        record.setdefault("snapshot_id", snapshot_id)
        normalized_states.append(record)
    source_bundle = DependencySourceBundle(
        action_catalog=tuple(payload["actions"]),
        rule_registry=tuple(payload.get("rules", [])),
        evidence_registry=tuple(payload.get("evidence", [])),
        state_records=tuple(normalized_states),
        hitl_requirements=tuple(payload.get("hitl_requirements", [])),
        hitl_receipts=tuple(payload.get("hitl_receipts", [])),
        resource_versions=dict(payload.get("resource_versions", {})),
        release_policy=dict(payload.get("release_policy", {})),
        explicit_dependencies=tuple(payload.get("explicit_dependencies", [])),
        aliases=dict(payload.get("aliases", {})),
    )
    return DependencyGoldCase(
        case_id=case_id,
        domain=domain,
        description=str(payload.get("description") or case_id),
        normalized_result=normalized,
        plan_version=plan,
        state_snapshot=snapshot,
        source_bundle=source_bundle,
        expected_dependencies=_expectations(payload, plan, snapshot_id),
    )


def load_gold_cases(path: str | Path) -> tuple[DependencyGoldCase, ...]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    domain = str(payload["domain"])
    defaults = payload.get("defaults", {})
    cases = []
    for item in payload["cases"]:
        merged = {**defaults, **item}
        cases.append(_case(merged, domain))
    return tuple(cases)


__all__ = ["DependencyGoldCase", "GOLD_TIME", "load_gold_cases"]
