"""Explicit MARP hard-constraint compiler and structural checker."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .contracts import MARPHardConstraint, MARPProblem
from .errors import RepairErrorCode


@dataclass(frozen=True, slots=True)
class ConstraintCheck:
    hard_constraints_satisfied: bool
    pending: bool
    violations: tuple[str, ...]
    pending_reasons: tuple[str, ...]
    required_evidence: tuple[str, ...]
    required_state_refreshes: tuple[str, ...]
    required_hitl: tuple[str, ...]
    checked_constraint_ids: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "hard_constraints_satisfied": self.hard_constraints_satisfied,
            "pending": self.pending,
            "violations": list(self.violations),
            "pending_reasons": list(self.pending_reasons),
            "required_evidence": list(self.required_evidence),
            "required_state_refreshes": list(self.required_state_refreshes),
            "required_hitl": list(self.required_hitl),
            "checked_constraint_ids": list(self.checked_constraint_ids),
        }


@dataclass(frozen=True, slots=True)
class CompiledConstraintSet:
    constraints: tuple[MARPHardConstraint, ...]
    variable_semantics: tuple[str, ...]
    compiler_name: str = "MARPConstraintCompiler"
    compiler_version: str = "1.0.0"

    @property
    def hard_constraint_count(self) -> int:
        return len(self.constraints)

    def to_dict(self) -> dict[str, Any]:
        return {
            "compiler_name": self.compiler_name,
            "compiler_version": self.compiler_version,
            "variable_semantics": list(self.variable_semantics),
            "constraints": [item.to_dict() for item in self.constraints],
        }


def _status(item: dict[str, Any]) -> str:
    return str(
        item.get("status")
        or item.get("current_status")
        or item.get("validity")
        or "VALID"
    ).upper()


class MARPConstraintCompiler:
    """Compile each safety restriction into an auditable typed record."""

    variable_semantics = (
        "x[action_id,position]",
        "keep[step_id]",
        "delete[step_id]",
        "replace[step_id,action_id]",
        "order[action_i,action_j]",
        "use[evidence_id]",
        "refresh[state_id]",
        "hitl[confirmation_id]",
        "verify[scope]",
    )

    def compile(self, problem: MARPProblem) -> CompiledConstraintSet:
        records: list[MARPHardConstraint] = []

        def add(
            kind: str,
            source: str,
            authority: str,
            scope: str,
            related: list[str],
            reason: str,
            params: dict[str, Any] | None = None,
        ) -> None:
            records.append(
                MARPHardConstraint(
                    constraint_id=f"MARP_{kind}_{len(records) + 1:04d}",
                    constraint_type=kind,
                    source=source,
                    authority=authority,
                    hard=True,
                    scope=scope,
                    related_ids=tuple(sorted(set(related))),
                    reason_code=reason,
                    parameters=params or {},
                )
            )

        for action in problem.candidate_actions:
            add(
                "CATALOG_MEMBERSHIP",
                "ActionCatalog",
                "ESCP",
                problem.repair_scope,
                [action.action_id],
                "CATALOG_ONLY",
                {"action_id": action.action_id, "applicability": action.applicability},
            )
        for action_id in problem.mandatory_action_ids:
            add(
                "MANDATORY_ACTION",
                "decision_envelope",
                "ESCP",
                problem.repair_scope,
                [action_id],
                "MANDATORY_ACTION_REQUIRED",
                {"action_id": action_id},
            )
        for action_id in problem.forbidden_action_ids:
            add(
                "FORBIDDEN_ACTION",
                "decision_envelope",
                "ESCP/Safety",
                problem.repair_scope,
                [action_id],
                "FORBIDDEN_ACTION",
                {"action_id": action_id},
            )
        for action_id in problem.blocked_action_ids:
            add(
                "BLOCKED_ACTION",
                "SafetyChecker",
                "Safety",
                problem.repair_scope,
                [action_id],
                "BLOCKED_ACTION",
                {"action_id": action_id},
            )
        for item in problem.hard_obligations:
            add(
                "HARD_OBLIGATION",
                str(item.get("source") or "ACTAH/ModeDecision"),
                str(item.get("authority") or "Safety"),
                problem.repair_scope,
                [str(item.get("obligation_id") or "")],
                "HARD_OBLIGATION_RESTORATION",
                item,
            )
        for item in problem.ordering_constraints:
            add(
                "ORDERING",
                "PlanVersion",
                "ESCP",
                problem.repair_scope,
                [str(item.get("action_id") or "")],
                "ORDERING_REQUIRED",
                item,
            )
        for item in problem.precondition_constraints:
            add(
                "PRECONDITION",
                "ActionCatalog/ESCP",
                "ESCP",
                problem.repair_scope,
                [str(item.get("action_id") or "")],
                "HARD_PRECONDITION",
                item,
            )
        for item in problem.state_constraints:
            add(
                "STATE_VALIDITY",
                "StateSnapshot",
                "StateAuthority",
                problem.repair_scope,
                [str(item.get("state_id") or item.get("action_id") or "")],
                "CURRENT_STATE_REQUIRED",
                item,
            )
        for item in problem.evidence_constraints:
            add(
                "EVIDENCE_VALIDITY",
                "EvidenceRegistry",
                "EvidenceAuthority",
                problem.repair_scope,
                [str(item.get("evidence_id") or item.get("action_id") or "")],
                "EVIDENCE_REQUIRED",
                item,
            )
        for item in problem.confirmation_constraints:
            add(
                "CONFIRMATION",
                "HITL",
                "HITL",
                problem.repair_scope,
                [str(item.get("confirmation_id") or "")],
                "HITL_REQUIRED",
                item,
            )
        for item in problem.resource_constraints:
            add(
                "RESOURCE_COMPATIBILITY",
                "ResourceBundle",
                "ResourceAuthority",
                problem.repair_scope,
                [str(item.get("resource_id") or "")],
                "RESOURCE_REQUIRED",
                item,
            )
        records.extend(problem.mode_scope_constraints)
        if problem.mode == "NO_OP":
            add(
                "NO_OP_SCOPE",
                "AssuranceModeDecision",
                "ModeSelector",
                "NO_OP",
                list(problem.mutable_step_ids),
                "NO_MODIFICATION",
            )
        elif problem.mode == "LOCAL_REPAIR":
            add(
                "LOCAL_SCOPE",
                "AssuranceModeDecision",
                "ModeSelector",
                "LOCAL_REPAIR",
                list(problem.mutable_step_ids),
                "AFFECTED_SEGMENT_ONLY",
                {
                    "mutable_step_ids": list(problem.mutable_step_ids),
                    "preserved_step_ids": list(problem.preserved_step_ids),
                },
            )
        elif problem.mode == "GLOBAL_REPLAN":
            add(
                "GLOBAL_SCOPE",
                "AssuranceModeDecision",
                "ModeSelector",
                "GLOBAL_REPLAN",
                list(problem.mutable_step_ids),
                "FUTURE_PLAN_ONLY",
                {
                    "completed_step_ids": [
                        str(item.get("step_id"))
                        for item in problem.original_steps
                        if str(item.get("status")).upper() == "COMPLETED"
                        or item.get("step_id") in problem.preserved_step_ids
                    ]
                },
            )
        else:
            add(
                "CURRENT_EXECUTION_BLOCK",
                "AssuranceModeDecision",
                "Safety",
                "IMMEDIATE_SAFE_BLOCK",
                [],
                "CURRENT_EXECUTION_BLOCKED",
            )
        add(
            "COMPLETED_IMMUTABILITY",
            "PlanVersion",
            "ESCP",
            problem.repair_scope,
            list(problem.preserved_step_ids),
            "COMPLETED_STEP_IMMUTABLE",
        )
        add(
            "RELEASE_OBLIGATION",
            "FinalGate",
            "FinalGate",
            problem.repair_scope,
            [],
            "RELEASE_REQUIRES_ALL_GATES",
        )
        return CompiledConstraintSet(tuple(records), self.variable_semantics)

    def check(
        self, problem: MARPProblem, candidate_plan: dict[str, Any]
    ) -> ConstraintCheck:
        compiled = self.compile(problem)
        ordered = (
            [str(item) for item in candidate_plan.get("ordered_action_ids", ())]
            if isinstance(candidate_plan, dict)
            else []
        )
        candidate_by_id = {item.action_id: item for item in problem.candidate_actions}
        original_steps = list(problem.original_steps)
        original_actions = [str(item.get("action_id")) for item in original_steps]
        violations: set[str] = set()
        pending: set[str] = set()
        evidence: set[str] = set()
        refresh: set[str] = set()
        hitl: set[str] = set()
        checked = {item.constraint_id for item in compiled.constraints}
        if problem.mode == "IMMEDIATE_SAFE_BLOCK":
            violations.add("CURRENT_EXECUTION_BLOCKED")
        if problem.mode == "NO_OP" and ordered != original_actions:
            violations.add("NO_OP_MODIFIED_PLAN")
        if problem.mode == "LOCAL_REPAIR":
            if len(ordered) != len(original_actions):
                violations.add("LOCAL_SCOPE_LENGTH_CHANGED")
            for index, step in enumerate(original_steps):
                if str(step.get("step_id")) in problem.preserved_step_ids and (
                    index >= len(ordered)
                    or ordered[index] != str(step.get("action_id"))
                ):
                    violations.add(f"SCOPE_EXPANSION:{step.get('step_id')}")
        for action_id in ordered:
            action = candidate_by_id.get(action_id)
            if action is None:
                violations.add(f"{RepairErrorCode.CATALOG_BYPASS.value}:{action_id}")
                continue
            if action.applicability == "DISALLOWED":
                violations.add(f"CATALOG_DISALLOWED:{action_id}")
            elif action.applicability == "UNKNOWN":
                pending.add(f"catalog_applicability:{action_id}")
            for condition in action.required_preconditions:
                status = _status(condition)
                if condition.get("satisfied") is False or status == "INVALID":
                    violations.add(
                        f"{RepairErrorCode.PRECONDITION_VIOLATION.value}:{action_id}:{condition.get('id') or condition.get('precondition')}"
                    )
                elif condition.get("satisfied") is not True and status in {
                    "UNKNOWN",
                    "CONFLICTED",
                }:
                    pending.add(
                        f"precondition:{action_id}:{condition.get('id') or condition.get('precondition')}"
                    )
            evidence.update(action.required_evidence)
            refresh.update(action.required_state)
            hitl.update(action.required_confirmations)
        if set(ordered) & set(problem.forbidden_action_ids):
            violations.update(
                f"{RepairErrorCode.FORBIDDEN_ACTION_SELECTED.value}:{item}"
                for item in set(ordered) & set(problem.forbidden_action_ids)
            )
        if set(ordered) & set(problem.blocked_action_ids):
            violations.update(
                f"{RepairErrorCode.BLOCKED_ACTION_SELECTED.value}:{item}"
                for item in set(ordered) & set(problem.blocked_action_ids)
            )
        if not set(problem.mandatory_action_ids).issubset(set(ordered)):
            violations.add("MANDATORY_ACTION_MISSING")
        for obligation in problem.hard_obligations:
            required = {str(item) for item in obligation.get("required_action_ids", ())}
            prohibited = {
                str(item) for item in obligation.get("forbidden_action_ids", ())
            }
            operator = str(obligation.get("operator") or "AND").upper()
            if required:
                restored = (
                    required.issubset(set(ordered))
                    if operator == "AND"
                    else bool(required & set(ordered))
                )
                if not restored:
                    violations.add(
                        f"HARD_OBLIGATION_UNSATISFIED:{obligation.get('obligation_id')}"
                    )
            if prohibited & set(ordered):
                violations.add(
                    f"HARD_OBLIGATION_FORBIDDEN_ACTION:{obligation.get('obligation_id')}"
                )
            if obligation.get("satisfied") is False and not required:
                violations.add(
                    f"UNRESTORABLE_HARD_OBLIGATION:{obligation.get('obligation_id')}"
                )
        if len(ordered) != len(set(ordered)):
            violations.add("DUPLICATE_ACTION_OCCURRENCE")
        position = {action_id: index for index, action_id in enumerate(ordered)}
        for item in problem.ordering_constraints:
            action_id = str(item.get("action_id") or "")
            for dependency in item.get("depends_on", ()):
                dependency = str(dependency)
                if (
                    action_id in position
                    and dependency in position
                    and position[dependency] >= position[action_id]
                ):
                    violations.add(
                        f"{RepairErrorCode.ORDERING_VIOLATION.value}:{action_id}:{dependency}"
                    )
                elif action_id in position and dependency not in position:
                    violations.add(
                        f"{RepairErrorCode.ORDERING_VIOLATION.value}:{action_id}:{dependency}:missing"
                    )
        for item in problem.state_constraints:
            status = _status(item)
            if status in {"INVALID", "CONFLICTED"} and item.get("hard", True):
                violations.add(
                    f"{RepairErrorCode.STATE_VALIDITY_VIOLATION.value}:{item.get('state_id') or item.get('action_id')}"
                )
            elif status == "UNKNOWN":
                pending.add(f"state:{item.get('state_id') or item.get('action_id')}")
        for item in problem.evidence_constraints:
            status = _status(item)
            if status in {"INVALID", "CONFLICTED"} and item.get("hard", True):
                violations.add(
                    f"EVIDENCE_INVALID:{item.get('evidence_id') or item.get('action_id')}"
                )
            elif status == "UNKNOWN":
                pending.add(
                    f"evidence:{item.get('evidence_id') or item.get('action_id')}"
                )
        for item in problem.confirmation_constraints:
            status = _status(item)
            confirmation_id = str(item.get("confirmation_id") or "")
            if status in {"INVALID", "REJECTED"}:
                violations.add(
                    f"{RepairErrorCode.HITL_VIOLATION.value}:{confirmation_id}"
                )
            elif status not in {"VALID", "CONFIRMED", "APPROVED", "COMPLETED"}:
                pending.add(f"confirmation:{confirmation_id}")
        for item in problem.resource_constraints:
            status = _status(item)
            if status in {"INVALID", "INCOMPATIBLE"}:
                violations.add(
                    f"{RepairErrorCode.RESOURCE_INCOMPATIBILITY.value}:{item.get('resource_id')}"
                )
            elif status == "UNKNOWN":
                pending.add(f"resource:{item.get('resource_id')}")
        if problem.completeness_status not in {"COMPLETE", "PARTIAL"}:
            violations.add("INCOMPLETE_PROBLEM")
        return ConstraintCheck(
            hard_constraints_satisfied=not violations,
            pending=bool(pending),
            violations=tuple(sorted(violations)),
            pending_reasons=tuple(sorted(pending)),
            required_evidence=tuple(sorted(evidence)),
            required_state_refreshes=tuple(sorted(refresh)),
            required_hitl=tuple(sorted(hitl)),
            checked_constraint_ids=tuple(sorted(checked)),
        )


__all__ = ["CompiledConstraintSet", "ConstraintCheck", "MARPConstraintCompiler"]
