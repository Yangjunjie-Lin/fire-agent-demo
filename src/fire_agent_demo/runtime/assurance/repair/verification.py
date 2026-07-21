"""Mandatory ESCP -> Safety -> HITL -> Final Gate candidate lifecycle."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from fire_agent_demo.runtime.stages.decision.escp.plan_verifier import verify_plan
from fire_agent_demo.runtime.stages.decision.escp.support_paths import build_support
from fire_agent_demo.runtime.stages.output.composer import build_composition_result
from fire_agent_demo.runtime.stages.output.final_gate import apply_final_gate
from fire_agent_demo.runtime.stages.safety.checker import run_safety_checker
from fire_agent_demo.runtime.stages.safety.hitl import run_human_in_the_loop

from ..contracts.common import stable_hash, utc_iso
from .constraints import ConstraintCheck, MARPConstraintCompiler
from .contracts import MARPProblem


@dataclass(slots=True)
class RepairVerificationContext:
    scene_id: str
    incident_id: str
    plan_id: str
    action_catalog: tuple[dict[str, Any], ...]
    evidence_registry: dict[str, Any]
    incident: dict[str, Any]
    risk_assessment: dict[str, Any]
    decision_envelope: dict[str, Any]
    canonical_input: dict[str, Any]
    routing_plan: dict[str, Any]
    agent_output_base: dict[str, Any] = field(default_factory=dict)
    blocked_actions: tuple[dict[str, Any], ...] = ()
    missing_confirmations: tuple[dict[str, Any], ...] = ()
    proof_records: tuple[dict[str, Any], ...] = ()
    human_responses: dict[str, Any] = field(default_factory=dict)
    state_input: dict[str, Any] | None = None
    resource_bundle_version: str = "unknown"
    policy_bundle_version: str = "unknown"
    verifier_versions: dict[str, str] = field(default_factory=dict)
    runtime_config: Any = None
    safety_adapter: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    hitl_adapter: Callable[[dict[str, Any], dict[str, Any]], dict[str, Any]] | None = (
        None
    )
    final_gate_adapter: Callable[..., dict[str, Any]] | None = None
    clock: Callable[[], Any] = lambda: "2026-01-02T03:04:05+00:00"


@dataclass(frozen=True, slots=True)
class CandidateVerificationResult:
    candidate_id: str
    schema_status: str
    catalog_status: str
    hard_constraint_status: str
    escp_status: str
    plan_verifier_status: str
    safety_status: str
    hitl_status: str
    final_gate_status: str
    accepted: bool
    release_eligibility: bool
    constraint_check: ConstraintCheck
    escp_result: dict[str, Any]
    safety_result: dict[str, Any]
    hitl_result: dict[str, Any]
    final_gate_result: dict[str, Any]
    runtime_result: dict[str, Any]
    rejection_reasons: tuple[str, ...]
    verification_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "schema_status": self.schema_status,
            "catalog_status": self.catalog_status,
            "hard_constraint_status": self.hard_constraint_status,
            "escp_status": self.escp_status,
            "plan_verifier_status": self.plan_verifier_status,
            "safety_status": self.safety_status,
            "hitl_status": self.hitl_status,
            "final_gate_status": self.final_gate_status,
            "accepted": self.accepted,
            "release_eligibility": self.release_eligibility,
            "constraint_check": self.constraint_check.to_dict(),
            "escp_result": deepcopy(self.escp_result),
            "safety_result": deepcopy(self.safety_result),
            "hitl_result": deepcopy(self.hitl_result),
            "final_gate_result": deepcopy(self.final_gate_result),
            "runtime_result": deepcopy(self.runtime_result),
            "rejection_reasons": list(self.rejection_reasons),
            "verification_hash": self.verification_hash,
        }


def _proofs(
    action_ids: list[str], context: RepairVerificationContext
) -> list[dict[str, Any]]:
    explicit = {
        str(item.get("action_id")): deepcopy(item)
        for item in context.proof_records
        if isinstance(item, dict) and item.get("action_id")
    }
    catalog = {
        str(item.get("action_id")): item
        for item in context.action_catalog
        if isinstance(item, dict) and item.get("action_id")
    }
    result: list[dict[str, Any]] = []
    for action_id in action_ids:
        if action_id in explicit:
            result.append(explicit[action_id])
            continue
        action = catalog.get(action_id, {})
        embedded = action.get("assurance_proof")
        if isinstance(embedded, dict):
            result.append({**deepcopy(embedded), "action_id": action_id})
            continue
        result.append(
            build_support(
                action,
                registry=context.evidence_registry,
                incident=context.incident,
                mandatory_confirmation_ids=[
                    str(item)
                    for item in context.decision_envelope.get(
                        "mandatory_confirmation_ids", ()
                    )
                ],
            )
        )
    return result


class CandidateVerificationPipeline:
    """Invoke every existing authority in order and fail closed on any gap."""

    def verify(
        self,
        *,
        problem: MARPProblem,
        candidate_plan: Mapping[str, Any],
        context: RepairVerificationContext,
    ) -> CandidateVerificationResult:
        plan = (
            deepcopy(dict(candidate_plan))
            if isinstance(candidate_plan, Mapping)
            else {}
        )
        ordered = [str(item) for item in plan.get("ordered_action_ids", ())]
        candidate_id = f"RCAND_{stable_hash({'problem_hash': problem.problem_hash, 'plan': plan})[:24].upper()}"
        reasons: set[str] = set()
        schema_status = (
            "PASSED"
            if isinstance(plan.get("ordered_action_ids"), list) and ordered
            else "REJECTED"
        )
        if schema_status != "PASSED":
            reasons.add("SCHEMA_VALIDATION_FAILED")
        catalog_lookup = {
            str(item.get("action_id")): deepcopy(item)
            for item in context.action_catalog
            if isinstance(item, dict) and item.get("action_id")
        }
        catalog_status = (
            "PASSED" if set(ordered).issubset(set(catalog_lookup)) else "REJECTED"
        )
        if catalog_status != "PASSED":
            reasons.add("CATALOG_VALIDATION_FAILED")
        normalized_plan = {
            "plan_id": context.plan_id,
            "strategy": "marp_candidate",
            "ordered_action_ids": ordered,
            "dependencies": deepcopy(
                plan.get("dependencies")
                or [
                    {
                        "action_id": action_id,
                        "depends_on": list(
                            catalog_lookup.get(action_id, {}).get("dependencies") or []
                        ),
                    }
                    for action_id in ordered
                ]
            ),
            "preconditions": [
                {
                    "action_id": action_id,
                    "preconditions": deepcopy(
                        catalog_lookup.get(action_id, {}).get("preconditions") or []
                    ),
                }
                for action_id in ordered
            ],
            "support_coverage": 0.0,
            "unresolved_uncertainties": [],
            "estimated_cost": {"real_world_execution_allowed": False},
            "requires_human_confirmation": any(
                bool(
                    catalog_lookup.get(action_id, {}).get("requires_human_confirmation")
                )
                for action_id in ordered
            ),
        }
        check = MARPConstraintCompiler().check(problem, normalized_plan)
        hard_status = (
            "REJECTED"
            if not check.hard_constraints_satisfied
            else "PENDING"
            if check.pending
            else "PASSED"
        )
        reasons.update(check.violations)
        supports = _proofs(ordered, context) if catalog_status == "PASSED" else []
        escp_verification = verify_plan(
            normalized_plan,
            supports=supports,
            action_catalog=list(context.action_catalog),
            registry=deepcopy(context.evidence_registry),
            mandatory_action_ids=[
                str(item)
                for item in context.decision_envelope.get("mandatory_actions", ())
            ],
            forbidden_action_ids=[
                str(item)
                for item in context.decision_envelope.get("forbidden_action_ids", ())
            ],
            blocked_action_ids=[
                str(item.get("blocked_action_id") or item.get("action_id"))
                for item in context.decision_envelope.get(
                    "mandatory_blocked_actions", ()
                )
                if isinstance(item, dict)
            ],
            mandatory_confirmation_ids=[
                str(item)
                for item in context.decision_envelope.get(
                    "mandatory_confirmation_ids", ()
                )
            ],
        )
        if (
            schema_status != "PASSED"
            or catalog_status != "PASSED"
            or hard_status != "PASSED"
        ):
            escp_verification = {
                **escp_verification,
                "plan_valid": False,
                "verifier_decision": "reject",
                "repair_precheck_failed": True,
            }
        escp_status = (
            "PASSED" if escp_verification.get("plan_valid") is True else "REJECTED"
        )
        if escp_status != "PASSED":
            reasons.add("ESCP_REJECTED")
        selected_actions = [
            catalog_lookup[action_id]
            for action_id in ordered
            if action_id in catalog_lookup
        ]
        escp_result = {
            "schema_version": "escp-agent-decision-v1",
            "candidate_plans": [normalized_plan],
            "selected_plan_id": context.plan_id,
            "selected_actions": selected_actions if escp_status == "PASSED" else [],
            "proof_carrying_supports": supports if escp_status == "PASSED" else [],
            "required_confirmations": list(
                context.decision_envelope.get("mandatory_confirmation_ids", ())
            ),
            "verification_result": escp_verification,
            "revision_count": 0,
            "next_stage": "safety_checker",
            "real_world_execution_allowed": False,
        }
        agent = deepcopy(context.agent_output_base)
        agent.update(
            {
                "action_catalog": list(context.action_catalog),
                "candidate_actions": selected_actions
                if escp_status == "PASSED"
                else [],
                "escp_selected_actions": selected_actions
                if escp_status == "PASSED"
                else [],
                "proof_carrying_supports": supports if escp_status == "PASSED" else [],
                "escp_decision": escp_result,
                "decision_envelope": deepcopy(context.decision_envelope),
                "evidence_registry": deepcopy(context.evidence_registry),
                "risk_assessment": deepcopy(context.risk_assessment),
                "blocked_actions": list(context.blocked_actions),
                "missing_confirmations": list(context.missing_confirmations),
                "real_world_execution_allowed": False,
            }
        )
        safety_payload = {"agent_brain": agent, "real_world_execution_allowed": False}
        try:
            safety_result = (
                context.safety_adapter(safety_payload)
                if context.safety_adapter
                else run_safety_checker(
                    safety_payload,
                    runtime_config=context.runtime_config,
                    evaluation_time=context.clock(),
                )
            )
        except Exception as exc:
            safety_result = {
                "schema_version": "safety-decision-v2",
                "decision_status": "unavailable_fail_closed",
                "error": type(exc).__name__,
                "real_world_execution_allowed": False,
            }
        safety_status = str(
            safety_result.get("decision_status")
            or safety_result.get("status")
            or "unavailable_fail_closed"
        )
        safety_passed = safety_status in {"approved", "approved_with_confirmation"}
        if not safety_passed:
            reasons.add("SAFETY_DENY")
        try:
            hitl_result = (
                context.hitl_adapter(safety_result, context.human_responses)
                if context.hitl_adapter
                else run_human_in_the_loop(
                    safety_result,
                    human_responses=context.human_responses,
                    runtime_config=context.runtime_config,
                )
            )
        except Exception as exc:
            hitl_result = {
                "status": "unavailable_fail_closed",
                "error": type(exc).__name__,
                "real_world_execution_allowed": False,
            }
        hitl_status = str(
            hitl_result.get("status")
            or hitl_result.get("hitl_status")
            or "unavailable_fail_closed"
        )
        hitl_passed = hitl_status in {
            "human_confirmed",
            "human_confirmation_not_required",
        }
        if not hitl_passed:
            reasons.add("HITL_PENDING_OR_REJECTED")
        try:
            composition = build_composition_result(
                canonical_input=deepcopy(context.canonical_input),
                routing_plan=deepcopy(context.routing_plan),
                agent_output=agent,
                safety_result=safety_result,
                hitl_result=hitl_result,
                escp_result=escp_result,
                evidence_registry=deepcopy(context.evidence_registry),
                risk_assessment=deepcopy(context.risk_assessment),
            )
            final_kwargs = {
                "briefing": composition["structured_briefing"],
                "display_text": composition["display_text"],
                "canonical_input": deepcopy(context.canonical_input),
                "routing_plan": deepcopy(context.routing_plan),
                "risk_assessment": deepcopy(context.risk_assessment),
                "safety_result": safety_result,
                "hitl_result": hitl_result,
                "render_plan": composition["render_plan"],
                "escp_result": escp_result,
                "evidence_registry": deepcopy(context.evidence_registry),
                "original_safety_input": safety_payload,
            }
            final_result = (
                context.final_gate_adapter(**final_kwargs)
                if context.final_gate_adapter
                else apply_final_gate(**final_kwargs)
            )
        except Exception as exc:
            final_result = {
                "schema_version": "final-gate-decision-v3",
                "release_status": "unavailable_fail_closed",
                "action_briefing_released": False,
                "error": type(exc).__name__,
                "real_world_execution_allowed": False,
            }
        final_status = str(
            final_result.get("release_status")
            or final_result.get("final_status")
            or "unavailable_fail_closed"
        )
        final_passed = (
            final_status in {"released", "released_with_disclosures"}
            and final_result.get("action_briefing_released") is True
        )
        if not final_passed:
            reasons.add("FINAL_GATE_DENY")
        accepted = bool(
            schema_status == catalog_status == hard_status == escp_status == "PASSED"
            and safety_passed
            and hitl_passed
            and final_passed
        )
        runtime_result = {
            "schema_version": "pipeline-result-v1",
            "scene_id": context.scene_id,
            "incident_id": context.incident_id,
            "trace_id": f"TRACE_REPAIR_{candidate_id}",
            "run_id": f"RUN_REPAIR_{candidate_id}",
            "created_at": utc_iso(context.clock()),
            "agent_output": agent,
            "escp_result": escp_result,
            "evidence_registry": deepcopy(context.evidence_registry),
            "safety_result": safety_result,
            "hitl_result": hitl_result,
            "final_gate_result": final_result,
            "resource_bundle_version": context.resource_bundle_version,
            "policy_bundle_version": context.policy_bundle_version,
            "verifier_versions": deepcopy(context.verifier_versions),
            "real_world_execution_allowed": False,
            "allow_persist": False,
        }
        semantic = {
            "candidate_id": candidate_id,
            "schema_status": schema_status,
            "catalog_status": catalog_status,
            "hard_constraint_status": hard_status,
            "escp_status": escp_status,
            "plan_verifier_status": str(
                escp_verification.get("verifier_decision") or "reject"
            ),
            "safety_status": safety_status,
            "hitl_status": hitl_status,
            "final_gate_status": final_status,
            "accepted": accepted,
            "release_eligibility": accepted,
            "constraint_check": check.to_dict(),
            "escp_result": escp_result,
            "safety_result": safety_result,
            "hitl_result": hitl_result,
            "final_gate_result": final_result,
            "runtime_result": runtime_result,
            "rejection_reasons": sorted(reasons),
        }
        verification_hash = stable_hash(semantic)
        return CandidateVerificationResult(
            candidate_id=candidate_id,
            schema_status=schema_status,
            catalog_status=catalog_status,
            hard_constraint_status=hard_status,
            escp_status=escp_status,
            plan_verifier_status=str(
                escp_verification.get("verifier_decision") or "reject"
            ),
            safety_status=safety_status,
            hitl_status=hitl_status,
            final_gate_status=final_status,
            accepted=accepted,
            release_eligibility=accepted,
            constraint_check=check,
            escp_result=escp_result,
            safety_result=safety_result,
            hitl_result=hitl_result,
            final_gate_result=final_result,
            runtime_result=runtime_result,
            rejection_reasons=tuple(sorted(reasons)),
            verification_hash=verification_hash,
        )


__all__ = [
    "CandidateVerificationPipeline",
    "CandidateVerificationResult",
    "RepairVerificationContext",
]
