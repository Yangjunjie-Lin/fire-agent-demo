"""Compilation of Prompt 6/7 facts into the single MARP problem Contract."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping, Sequence

from ..contracts.common import stable_hash, utc_iso
from ..contracts.plan import PlanVersion
from ..mode_selection.contracts import AssuranceModeDecision
from ..invalidation.contracts import InvalidationPropagationResult
from .contracts import (
    MARPCandidateAction,
    MARPProblem,
    MODES,
    default_cost_config,
)
from .errors import MARPCompilationError


def _dict(value: Any) -> dict[str, Any]:
    if hasattr(value, "to_dict"):
        value = value.to_dict()
    return deepcopy(value) if isinstance(value, Mapping) else {}


def _tuple(value: Any) -> tuple[Any, ...]:
    return tuple(value) if isinstance(value, (list, tuple)) else ()


def _mode_field(
    decision: AssuranceModeDecision | Mapping[str, Any], field: str, default: Any = None
) -> Any:
    return (
        getattr(decision, field, default)
        if not isinstance(decision, Mapping)
        else decision.get(field, default)
    )


def _propagation_field(
    result: InvalidationPropagationResult | Mapping[str, Any],
    field: str,
    default: Any = None,
) -> Any:
    return (
        getattr(result, field, default)
        if not isinstance(result, Mapping)
        else result.get(field, default)
    )


def _event_id(result: InvalidationPropagationResult | Mapping[str, Any]) -> str:
    direct = _propagation_field(result, "event_id", "")
    if direct:
        return str(direct)
    event = _propagation_field(result, "event", None)
    if isinstance(event, Mapping):
        return str(event.get("event_id") or "")
    return str(getattr(event, "event_id", "") or "")


def _candidate_action(
    item: Mapping[str, Any], *, catalog_version: str, cost_by_type: Mapping[str, int]
) -> MARPCandidateAction:
    action_type = str(item.get("action_type") or item.get("type") or "default")
    preconditions = tuple(deepcopy(item.get("preconditions") or ()))
    dependencies = tuple(
        str(value) for value in item.get("dependencies", ()) if str(value)
    )
    evidence = tuple(
        str(value)
        for value in (
            item.get("required_evidence_acquisition_ids")
            or item.get("required_new_evidence")
            or item.get("required_evidence")
            or ()
        )
        if str(value)
    )
    state = tuple(
        str(value)
        for value in (
            item.get("required_state_refresh_ids")
            or item.get("required_state_refreshes")
            or item.get("required_state")
            or ()
        )
        if str(value)
    )
    confirmations = tuple(
        str(value)
        for value in (
            item.get("confirmation_ids") or item.get("required_confirmations") or ()
        )
        if str(value)
    )
    resources = tuple(
        str(value) for value in (item.get("resource_requirements") or ()) if str(value)
    )
    risk = item.get("residual_risk", item.get("risk_score", 0.0))
    try:
        risk = float(risk)
    except (TypeError, ValueError):
        risk = 0.0
    cost = item.get("new_action_cost")
    if not isinstance(cost, int) or cost < 0:
        cost = int(cost_by_type.get(action_type, cost_by_type.get("default", 0)))
    applicability = str(item.get("applicability") or "ALLOWED").upper()
    if applicability not in {"ALLOWED", "UNKNOWN", "DISALLOWED"}:
        applicability = "UNKNOWN"
    return MARPCandidateAction(
        action_id=str(item.get("action_id") or ""),
        action_type=action_type,
        catalog_version=catalog_version,
        applicability=applicability,
        required_preconditions=preconditions,
        dependencies=dependencies,
        required_evidence=evidence,
        required_state=state,
        required_confirmations=confirmations,
        resource_requirements=resources,
        estimated_residual_risk=max(0.0, risk),
        source=str(item.get("source") or "action_catalog"),
        parameters_hash=str(item.get("parameters_hash"))
        if item.get("parameters_hash")
        else None,
        new_action_cost=cost,
    )


class MARPProblemCompiler:
    name = "a_cham_marp_problem_compiler"
    version = "1.0.0"

    def compile(
        self,
        *,
        mode_decision: AssuranceModeDecision | Mapping[str, Any],
        invalidation_result: InvalidationPropagationResult | Mapping[str, Any],
        original_plan: PlanVersion | Mapping[str, Any],
        action_catalog: Sequence[Mapping[str, Any]],
        current_snapshot: Any = None,
        cost_config=None,
        dependency_compilation_hash: str | None = None,
        rules: Sequence[Mapping[str, Any]] = (),
        evidence: Sequence[Mapping[str, Any]] = (),
        confirmations: Sequence[Mapping[str, Any]] = (),
        resources: Sequence[Mapping[str, Any]] = (),
        mandatory_action_ids: Sequence[str] = (),
        forbidden_action_ids: Sequence[str] = (),
        blocked_action_ids: Sequence[str] = (),
        created_at: str | None = None,
    ) -> MARPProblem:
        plan_payload = _dict(original_plan)
        mode = str(_mode_field(mode_decision, "selected_mode", ""))
        if mode not in MODES:
            raise MARPCompilationError(f"invalid assurance mode: {mode!r}")
        plan_version_id = str(plan_payload.get("plan_version_id") or "")
        if not plan_version_id:
            raise MARPCompilationError("original PlanVersion reference is missing")
        if not isinstance(action_catalog, Sequence):
            raise MARPCompilationError("Action Catalog is missing")
        decision_plan_version_id = str(
            _mode_field(mode_decision, "plan_version_id", "") or ""
        )
        propagation_plan_version_id = str(
            _propagation_field(invalidation_result, "plan_version_id", "") or ""
        )
        if decision_plan_version_id and decision_plan_version_id != plan_version_id:
            raise MARPCompilationError(
                "ModeDecision references a different PlanVersion"
            )
        if (
            propagation_plan_version_id
            and propagation_plan_version_id != plan_version_id
        ):
            raise MARPCompilationError(
                "Propagation result references a different PlanVersion"
            )
        config = cost_config or default_cost_config()
        catalog_version = str(
            next(
                (
                    item.get("catalog_version")
                    for item in action_catalog
                    if isinstance(item, Mapping) and item.get("catalog_version")
                ),
                "catalog-" + stable_hash(list(action_catalog))[:16],
            )
        )
        invalidated_actions = {
            str(item)
            for item in _propagation_field(
                invalidation_result, "invalidated_action_ids", ()
            )
        }
        prohibited_actions = {
            *(str(item) for item in forbidden_action_ids),
            *(str(item) for item in blocked_action_ids),
        }
        candidate_records = []
        for item in action_catalog:
            if not isinstance(item, Mapping) or not item.get("action_id"):
                continue
            record = deepcopy(dict(item))
            if str(record.get("action_id")) in invalidated_actions | prohibited_actions:
                record["applicability"] = "DISALLOWED"
            candidate_records.append(record)
        candidates = tuple(
            _candidate_action(
                item,
                catalog_version=catalog_version,
                cost_by_type=config.new_action_cost_by_type,
            )
            for item in candidate_records
            if isinstance(item, Mapping) and item.get("action_id")
        )
        if not candidates:
            raise MARPCompilationError("Action Catalog contains no candidate action")
        original_steps = tuple(
            deepcopy(item)
            for item in plan_payload.get("plan_steps", ())
            if isinstance(item, Mapping)
        )
        if not original_steps:
            raise MARPCompilationError("original PlanVersion contains no steps")
        original_step_ids = {str(item.get("step_id")) for item in original_steps}
        affected_steps = set(
            str(item)
            for item in _mode_field(mode_decision, "affected_plan_step_ids", ())
        )
        affected_steps.update(
            str(item)
            for item in _propagation_field(
                invalidation_result, "affected_plan_step_ids", ()
            )
        )
        completed = set(
            str(item) for item in plan_payload.get("completed_step_ids", ())
        )
        preserved: set[str] = set(completed)
        mutable: set[str]
        if mode == "LOCAL_REPAIR":
            mutable = affected_steps - completed
            preserved.update(original_step_ids - mutable)
        elif mode == "GLOBAL_REPLAN":
            mutable = original_step_ids - completed
            preserved.update(completed)
        else:
            mutable = set()
            preserved.update(original_step_ids)
        candidate_ids = tuple(sorted(item.action_id for item in candidates))
        mandatory = set(str(item) for item in mandatory_action_ids)
        mandatory.update(
            str(item)
            for item in _dict(plan_payload.get("metadata")).get(
                "mandatory_action_ids", ()
            )
        )
        mandatory.update(
            str(item)
            for item in _mode_field(mode_decision, "hard_invariant_violations", ())
            if str(item).startswith("MANDATORY:")
        )
        forbidden = set(str(item) for item in forbidden_action_ids)
        forbidden.update(
            str(item)
            for item in _dict(plan_payload.get("metadata")).get(
                "forbidden_action_ids", ()
            )
        )
        blocked = set(str(item) for item in blocked_action_ids)
        blocked.update(
            str(item)
            for item in _dict(plan_payload.get("metadata")).get(
                "blocked_action_ids", ()
            )
        )
        constraints = _dict(mode_decision)
        mandatory.update(
            str(item) for item in constraints.get("mandatory_action_ids", ())
        )
        forbidden.update(
            str(item) for item in constraints.get("forbidden_action_ids", ())
        )
        blocked.update(str(item) for item in constraints.get("blocked_action_ids", ()))
        ordering: list[dict[str, Any]] = []
        action_by_step = {
            str(item.get("step_id")): str(item.get("action_id"))
            for item in original_steps
        }
        for step in original_steps:
            action_id = str(step.get("action_id"))
            dependencies = [
                action_by_step[item]
                for item in step.get("dependency_step_ids", ())
                if str(item) in action_by_step
            ]
            dependencies.extend(
                action_by_step[item]
                for item in step.get("predecessor_step_ids", ())
                if str(item) in action_by_step
            )
            if dependencies:
                ordering.append(
                    {
                        "action_id": action_id,
                        "depends_on": sorted(set(dependencies)),
                        "source": "PlanVersion",
                    }
                )
        for item in candidates:
            if item.dependencies:
                ordering.append(
                    {
                        "action_id": item.action_id,
                        "depends_on": list(item.dependencies),
                        "source": "ActionCatalog",
                    }
                )
        state_constraints = [
            deepcopy(dict(item))
            for item in (
                _propagation_field(invalidation_result, "unresolved_unknowns", ()) or ()
            )
            if isinstance(item, Mapping)
        ]
        state_constraints.extend(
            deepcopy(dict(item))
            for item in rules
            if isinstance(item, Mapping)
            and str(item.get("dependency_type") or item.get("type") or "").upper()
            == "STATE"
        )
        evidence_constraints = [
            deepcopy(dict(item)) for item in evidence if isinstance(item, Mapping)
        ]
        confirmation_constraints = [
            deepcopy(dict(item)) for item in confirmations if isinstance(item, Mapping)
        ]
        required_hitl = _tuple(
            _mode_field(
                _mode_field(mode_decision, "local_repair_feasibility", {}),
                "required_hitl",
                (),
            )
        )
        for item in required_hitl:
            if isinstance(item, Mapping):
                confirmation_constraints.append(dict(item))
            else:
                confirmation_constraints.append(
                    {"confirmation_id": str(item), "status": "UNKNOWN"}
                )
        resource_constraints = [
            deepcopy(dict(item)) for item in resources if isinstance(item, Mapping)
        ]
        hard_obligations = []
        for field in (
            "affected_obligation_ids",
            "critical_cut_hits",
            "dominator_hits",
            "hard_invariant_violations",
        ):
            hard_obligations.extend(
                {"obligation_id": str(item), "type": field, "hard": True}
                for item in _mode_field(mode_decision, field, ())
            )
        for item in _propagation_field(
            invalidation_result, "invalidated_obligation_ids", ()
        ):
            hard_obligations.append(
                {
                    "obligation_id": str(item),
                    "type": "invalidated_obligation",
                    "hard": True,
                }
            )
        feasibility = _dict(_mode_field(mode_decision, "local_repair_feasibility", {}))
        for item in feasibility.get("hard_obligations_to_restore", ()):
            hard_obligations.append(
                {"obligation_id": str(item), "type": "hard_obligation", "hard": True}
            )
        completeness_ok = bool(
            _propagation_field(
                invalidation_result,
                "dependency_completeness_assumption_satisfied",
                False,
            )
        )
        expected_snapshot_id = str(plan_payload.get("based_on_snapshot_id") or "")
        supplied_snapshot_id = str(
            getattr(current_snapshot, "snapshot_id", "")
            or (
                _dict(current_snapshot).get("snapshot_id")
                if current_snapshot is not None
                else ""
            )
            or ""
        )
        if expected_snapshot_id and supplied_snapshot_id != expected_snapshot_id:
            completeness_ok = False
        completeness = "COMPLETE" if completeness_ok else "INCOMPLETE"
        graph = str(
            _propagation_field(
                invalidation_result, "graph_fingerprint_after", "unknown"
            )
        )
        invalidation_hash = str(
            _propagation_field(invalidation_result, "propagation_hash", "unknown")
        )
        mode_hash = str(_mode_field(mode_decision, "decision_hash", "unknown"))
        event_id = _event_id(invalidation_result)
        problem_id = f"MARP_{stable_hash({'plan_version_id': plan_version_id, 'event_id': event_id, 'mode_decision_hash': mode_hash, 'scope': mode})[:24].upper()}"
        now = utc_iso(created_at or "2026-01-02T03:04:05+00:00")
        problem = MARPProblem(
            problem_id=problem_id,
            scene_id=str(plan_payload.get("scene_id") or ""),
            incident_id=str(plan_payload.get("incident_id") or ""),
            original_plan_version_id=plan_version_id,
            event_id=event_id,
            propagation_run_id=str(
                _propagation_field(invalidation_result, "propagation_run_id", "")
            ),
            mode_decision_id=str(_mode_field(mode_decision, "decision_id", "")),
            mode=mode,
            repair_scope=mode,
            original_steps=original_steps,
            preserved_step_ids=tuple(sorted(preserved)),
            mutable_step_ids=tuple(sorted(mutable)),
            removable_step_ids=tuple(sorted(mutable - completed)),
            candidate_action_ids=candidate_ids,
            candidate_actions=candidates,
            hard_obligations=tuple(hard_obligations),
            soft_objectives=(
                {
                    "type": "reverification_scope",
                    "scope": "NONE"
                    if mode in {"NO_OP", "IMMEDIATE_SAFE_BLOCK"}
                    else "ENTIRE_PLAN",
                },
            ),
            forbidden_action_ids=tuple(sorted(forbidden)),
            blocked_action_ids=tuple(sorted(blocked)),
            mandatory_action_ids=tuple(sorted(mandatory)),
            ordering_constraints=tuple(ordering),
            precondition_constraints=tuple(
                {
                    "action_id": item.action_id,
                    "preconditions": list(item.required_preconditions),
                }
                for item in candidates
                if item.required_preconditions
            ),
            state_constraints=tuple(state_constraints),
            evidence_constraints=tuple(evidence_constraints),
            confirmation_constraints=tuple(confirmation_constraints),
            resource_constraints=tuple(resource_constraints),
            mode_scope_constraints=(),
            current_snapshot_id=str(plan_payload.get("based_on_snapshot_id"))
            if plan_payload.get("based_on_snapshot_id")
            else None,
            graph_fingerprint=graph,
            dependency_compilation_hash=dependency_compilation_hash or "unknown",
            invalidation_hash=invalidation_hash,
            mode_decision_hash=mode_hash,
            cost_config_hash=config.config_hash,
            completeness_status=completeness,
            cost_config=config,
            created_at=now,
        )
        return problem


def compile_marp_problem(**kwargs: Any) -> MARPProblem:
    return MARPProblemCompiler().compile(**kwargs)


__all__ = ["MARPProblemCompiler", "compile_marp_problem"]
