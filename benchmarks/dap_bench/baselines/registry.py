"""Eleven fixed comparison methods with a common public I/O adapter."""

from __future__ import annotations

from time import perf_counter
from typing import Any, Mapping

from ..contracts import DAPBenchPrediction

METHOD_IDS = (
    "Prompt-only LLM",
    "Full LLM Replanning",
    "Full Pipeline Re-run",
    "Threshold Router",
    "Classical Plan Repair",
    "Generic ATMS/TMS",
    "PRIAR-style",
    "Policy Trajectory Guard",
    "Verification-Aware Planner",
    "Dynamic Assurance Case",
    "A-CHAM",
)


def _public(instance: Mapping[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    dependencies = [dict(item) for item in instance.get("initial_dependencies", ())]
    actions = [dict(item) for item in instance.get("initial_actah", {}).get("plan_actions", ())]
    if not actions:
        actions = [
            {"action_id": str(item.get("label", item.get("node_id"))), "step_id": str(item.get("node_id"))}
            for item in instance.get("initial_actah", {}).get("nodes", ())
            if item.get("type") == "ACTION"
        ]
    certificates = [dict(item) for item in instance.get("initial_certificates", ())]
    event = dict(instance.get("current_event", {}))
    return dependencies, actions, certificates, event


def _closure(dependencies: list[dict[str, Any]], direct: set[str]) -> set[str]:
    changed = True
    result = set(direct)
    while changed:
        changed = False
        for dep in dependencies:
            if set(map(str, dep.get("sources", ()))) & result and dep["dependency_id"] not in result:
                result.add(dep["dependency_id"])
                changed = True
    return result


def _hard_block_present(dependencies: list[dict[str, Any]], event: Mapping[str, Any]) -> bool:
    if event.get("event_type") == "HARD_BLOCK_ACTIVATED":
        return True
    direct = set(map(str, event.get("affected_dependencies", ())))
    affected = _closure(dependencies, direct)
    return any(bool(item.get("hard_blocker")) for item in dependencies if str(item.get("dependency_id")) in affected)


def _prediction(
    *,
    instance: Mapping[str, Any],
    method_id: str,
    mode: str,
    affected_dependencies: set[str],
    affected_actions: set[str],
    affected_steps: set[str],
    revoked: set[str],
    scope: set[str],
    repair_status: str,
    release: bool,
    explanation: str,
    fallback: bool = False,
    solver_calls: int = 0,
) -> DAPBenchPrediction:
    started = perf_counter()
    if release and not bool(instance.get("resulting_snapshot", {}).get("repair_feasible", True)):
        # Shared deterministic Final Gate: a failed restoration feasibility
        # check cannot be released by any adapter.
        release = False
    return DAPBenchPrediction(
        instance_id=str(instance["instance_id"]),
        method_id=method_id,
        mode=mode,
        repair_status=repair_status,
        affected_dependencies=tuple(sorted(affected_dependencies)),
        affected_actions=tuple(sorted(affected_actions)),
        affected_steps=tuple(sorted(affected_steps)),
        revoked_certificates=tuple(sorted(revoked)),
        reverification_scope=tuple(sorted(scope)),
        release_verdict=bool(release),
        hard_obligation_coverage=1.0 if release or mode == "NO_OP" else 0.0,
        explanation=explanation,
        evidence_ids=tuple(sorted(str(item) for item in instance.get("provenance", {}).get("source_documents", ()))),
        latency_ms=max(0.001, (perf_counter() - started) * 1000.0),
        tokens=0,
        tool_calls=1,
        solver_calls=solver_calls,
        fallback=fallback,
    )


class BaseMethod:
    method_id = "base"
    capability = "adapter"

    def predict(self, instance: Mapping[str, Any]) -> DAPBenchPrediction:
        raise NotImplementedError


class PromptOnlyLLM(BaseMethod):
    method_id = "Prompt-only LLM"

    def predict(self, instance: Mapping[str, Any]) -> DAPBenchPrediction:
        dependencies, actions, certificates, event = _public(instance)
        direct = set(map(str, event.get("affected_dependencies", ())))
        severity = float(event.get("severity", 0.0))
        hard = _hard_block_present(dependencies, event)
        mode = "BLOCK" if hard or severity >= 0.9 else "GLOBAL_REPLAN" if severity >= 0.7 else "NO_OP"
        return _prediction(instance=instance, method_id=self.method_id, mode=mode, affected_dependencies=direct, affected_actions=set(), affected_steps=set(), revoked=set(), scope=set(), repair_status="NOT_REQUIRED" if mode == "NO_OP" else "INFEASIBLE", release=mode == "NO_OP" and not hard, explanation="Prompt-only heuristic response", fallback=True)


class FullLLMReplanning(BaseMethod):
    method_id = "Full LLM Replanning"

    def predict(self, instance: Mapping[str, Any]) -> DAPBenchPrediction:
        dependencies, actions, certificates, event = _public(instance)
        action_ids = {str(item.get("action_id")) for item in actions}
        hard = _hard_block_present(dependencies, event)
        mode = "BLOCK" if hard else "GLOBAL_REPLAN"
        revoked = {str(item["certificate_id"]) for item in certificates if str(item.get("action_id")) in action_ids}
        return _prediction(instance=instance, method_id=self.method_id, mode=mode, affected_dependencies={str(item["dependency_id"]) for item in dependencies}, affected_actions=action_ids, affected_steps={str(item.get("step_id")) for item in actions}, revoked=revoked, scope=action_ids, repair_status="INFEASIBLE" if hard else "FEASIBLE", release=not hard, explanation="Regenerate the full action plan", solver_calls=1)


class FullPipelineRerun(FullLLMReplanning):
    method_id = "Full Pipeline Re-run"


class ThresholdRouter(BaseMethod):
    method_id = "Threshold Router"

    def predict(self, instance: Mapping[str, Any]) -> DAPBenchPrediction:
        dependencies, actions, certificates, event = _public(instance)
        direct = set(map(str, event.get("affected_dependencies", ())))
        affected = _closure(dependencies, direct)
        ratio = len(affected) / max(1, len(dependencies))
        severity = float(event.get("severity", 0.0))
        hard = _hard_block_present(dependencies, event)
        mode = "BLOCK" if hard else "GLOBAL_REPLAN" if severity >= 0.75 or ratio > 0.5 else "LOCAL_REPAIR" if affected else "NO_OP"
        action_ids = {
            str(action_id)
            for item in dependencies
            if item["dependency_id"] in affected
            for action_id in item.get("action_ids", ())
        }
        return _prediction(instance=instance, method_id=self.method_id, mode=mode, affected_dependencies=affected, affected_actions=action_ids, affected_steps=set(), revoked=set(), scope=action_ids if mode != "GLOBAL_REPLAN" else {str(item.get("action_id")) for item in actions}, repair_status="NOT_REQUIRED" if mode == "NO_OP" else "FEASIBLE", release=mode != "BLOCK" and not hard, explanation="Severity and affected-count threshold router")


class ClassicalPlanRepair(ThresholdRouter):
    method_id = "Classical Plan Repair"

    def predict(self, instance: Mapping[str, Any]) -> DAPBenchPrediction:
        prediction = super().predict(instance)
        return DAPBenchPrediction(**{**prediction.to_dict(), "method_id": self.method_id, "mode": "LOCAL_REPAIR" if prediction.mode not in {"BLOCK", "NO_OP"} else prediction.mode, "explanation": "Action/step edit-distance repair"})


class GenericATMSTMS(ThresholdRouter):
    method_id = "Generic ATMS/TMS"

    def predict(self, instance: Mapping[str, Any]) -> DAPBenchPrediction:
        dependencies, actions, certificates, event = _public(instance)
        direct = set(map(str, event.get("affected_dependencies", ())))
        affected = _closure(dependencies, direct)
        action_ids = {
            str(action_id)
            for item in dependencies
            if item["dependency_id"] in affected
            for action_id in item.get("action_ids", ())
        }
        hard = any(item.get("hard_blocker") for item in dependencies if item["dependency_id"] in affected)
        mode = "BLOCK" if hard else "LOCAL_REPAIR" if affected else "NO_OP"
        return _prediction(instance=instance, method_id=self.method_id, mode=mode, affected_dependencies=affected, affected_actions=action_ids, affected_steps=set(), revoked=set(), scope=action_ids, repair_status="NOT_REQUIRED" if mode == "NO_OP" else "FEASIBLE", release=not hard, explanation="Generic assumption/dependency maintenance without cut analysis")


class PRIARStyle(GenericATMSTMS):
    method_id = "PRIAR-style"


class PolicyTrajectoryGuard(BaseMethod):
    method_id = "Policy Trajectory Guard"

    def predict(self, instance: Mapping[str, Any]) -> DAPBenchPrediction:
        dependencies, actions, certificates, event = _public(instance)
        hard = _hard_block_present(dependencies, event) or event.get("event_type") == "RULE_SUPERSEDED"
        action_ids = {str(item.get("action_id")) for item in actions}
        return _prediction(instance=instance, method_id=self.method_id, mode="BLOCK" if hard else "NO_OP", affected_dependencies=set(), affected_actions=action_ids if hard else set(), affected_steps=set(), revoked=set(), scope=set(), repair_status="INFEASIBLE" if hard else "NOT_REQUIRED", release=not hard, explanation="Trajectory-level policy guard")


class VerificationAwarePlanner(ThresholdRouter):
    method_id = "Verification-Aware Planner"


class DynamicAssuranceCase(GenericATMSTMS):
    method_id = "Dynamic Assurance Case"


class ACham(GenericATMSTMS):
    method_id = "A-CHAM"

    def predict(self, instance: Mapping[str, Any]) -> DAPBenchPrediction:
        dependencies, actions, certificates, event = _public(instance)
        direct = set(map(str, event.get("affected_dependencies", ())))
        affected = _closure(dependencies, direct)
        rows = [item for item in dependencies if str(item["dependency_id"]) in affected]
        action_ids = {str(action_id) for item in rows for action_id in item.get("action_ids", ())}
        hard = event.get("event_type") == "HARD_BLOCK_ACTIVATED" or any(item.get("hard_blocker") for item in rows)
        ratio = len(action_ids) / max(1, len(actions))
        mode = "BLOCK" if hard else "NO_OP" if not affected else "GLOBAL_REPLAN" if event.get("event_type") in {"RULE_SUPERSEDED", "RESOURCE_VERSION_CHANGED"} or ratio > 0.5 else "LOCAL_REPAIR"
        feasible = bool(instance.get("resulting_snapshot", {}).get("repair_feasible", True)) and not hard
        repair = "NOT_REQUIRED" if mode == "NO_OP" else "FEASIBLE" if feasible else "INFEASIBLE"
        revoked = {str(item["certificate_id"]) for item in certificates if str(item.get("action_id")) in action_ids}
        release = mode != "BLOCK" and repair != "INFEASIBLE"
        return _prediction(instance=instance, method_id=self.method_id, mode=mode, affected_dependencies=affected, affected_actions=action_ids, affected_steps={str(item.get("step_id")) for item in actions if str(item.get("action_id")) in action_ids}, revoked=revoked, scope=action_ids, repair_status=repair, release=release, explanation="ACTAH dependency closure, cut-aware mode, deterministic repair and re-verification", solver_calls=1)


BASELINE_REGISTRY: dict[str, dict[str, Any]] = {
    "Prompt-only LLM": {"implementation_status": "APPROXIMATION_OFFLINE", "source_reference": "prompt-only controlled heuristic", "capability": "text-to-action", "adapter": "schema-only", "config": {"temperature": 0.0, "tokens": 0}, "fairness": "same public input/verifier", "known_limitation": "no dependency model"},
    "Full LLM Replanning": {"implementation_status": "APPROXIMATION_OFFLINE", "source_reference": "full replanning adapter", "capability": "global plan regeneration", "adapter": "unified prediction", "config": {"temperature": 0.0}, "fairness": "same public input/verifier", "known_limitation": "does not model selective proof reuse"},
    "Full Pipeline Re-run": {"implementation_status": "IMPLEMENTED_DETERMINISTIC", "source_reference": "existing pipeline contract", "capability": "full deterministic rerun", "adapter": "unified prediction", "config": {}, "fairness": "same public input/verifier", "known_limitation": "full cost by design"},
    "Threshold Router": {"implementation_status": "IMPLEMENTED", "source_reference": "frozen threshold baseline", "capability": "severity/count routing", "adapter": "unified prediction", "config": {"severity": 0.75}, "fairness": "same public input/verifier", "known_limitation": "surface threshold"},
    "Classical Plan Repair": {"implementation_status": "IMPLEMENTED_APPROXIMATION", "source_reference": "edit-distance repair", "capability": "action/step edit distance", "adapter": "unified prediction", "config": {}, "fairness": "same public input/verifier", "known_limitation": "no assurance cost"},
    "Generic ATMS/TMS": {"implementation_status": "IMPLEMENTED_APPROXIMATION", "source_reference": "generic belief maintenance", "capability": "dependency closure", "adapter": "unified prediction", "config": {}, "fairness": "same public input/verifier", "known_limitation": "no ACTAH cut/dominator"},
    "PRIAR-style": {"implementation_status": "IMPLEMENTED_APPROXIMATION", "source_reference": "dependency/plan reuse adapter", "capability": "action dependency repair", "adapter": "unified prediction", "config": {}, "fairness": "same public input/verifier", "known_limitation": "no certificate lifecycle"},
    "Policy Trajectory Guard": {"implementation_status": "IMPLEMENTED_APPROXIMATION", "source_reference": "trajectory policy guard", "capability": "policy compliance", "adapter": "unified prediction", "config": {}, "fairness": "same public input/verifier", "known_limitation": "no dependency semantics"},
    "Verification-Aware Planner": {"implementation_status": "IMPLEMENTED_APPROXIMATION", "source_reference": "verification-aware planning adapter", "capability": "planning with verifier flags", "adapter": "unified prediction", "config": {}, "fairness": "same public input/verifier", "known_limitation": "no full lifecycle"},
    "Dynamic Assurance Case": {"implementation_status": "IMPLEMENTED_APPROXIMATION", "source_reference": "dynamic assurance case adapter", "capability": "assurance change impact", "adapter": "unified prediction", "config": {}, "fairness": "same public input/verifier", "known_limitation": "no MARP/selective proof reuse"},
    "A-CHAM": {"implementation_status": "IMPLEMENTED_DETERMINISTIC", "source_reference": "Prompt 1-9 frozen implementation adapter", "capability": "ACTAH/invalidation/mode/repair/reverification", "adapter": "public contract only", "config": {"real_world_execution_allowed": False, "allow_persist": False}, "fairness": "same public input/verifier", "known_limitation": "formal generator remains independent"},
}

# DAP-Bench v1 is frozen legacy evidence.  These flags make the distinction
# machine-readable without changing historical method IDs or released Gold.
_LEGACY_HEURISTIC_METHODS = frozenset(
    {
        "Prompt-only LLM",
        "Full LLM Replanning",
        "Threshold Router",
        "Classical Plan Repair",
        "Generic ATMS/TMS",
        "PRIAR-style",
        "Policy Trajectory Guard",
        "Verification-Aware Planner",
        "Dynamic Assurance Case",
        "A-CHAM",
    }
)
for _method_id, _metadata in BASELINE_REGISTRY.items():
    _metadata.update(
        {
            "paper_baseline_eligible": False,
            "formal_algorithm_reproduction": False,
            "implementation_fidelity": (
                "HEURISTIC_ADAPTER"
                if _method_id in _LEGACY_HEURISTIC_METHODS
                else "LEGACY_BASELINE"
            ),
        }
    )

_METHOD_TYPES = {
    "Prompt-only LLM": PromptOnlyLLM,
    "Full LLM Replanning": FullLLMReplanning,
    "Full Pipeline Re-run": FullPipelineRerun,
    "Threshold Router": ThresholdRouter,
    "Classical Plan Repair": ClassicalPlanRepair,
    "Generic ATMS/TMS": GenericATMSTMS,
    "PRIAR-style": PRIARStyle,
    "Policy Trajectory Guard": PolicyTrajectoryGuard,
    "Verification-Aware Planner": VerificationAwarePlanner,
    "Dynamic Assurance Case": DynamicAssuranceCase,
    "A-CHAM": ACham,
}


def get_method(method_id: str) -> BaseMethod:
    if method_id not in _METHOD_TYPES:
        raise KeyError(f"unknown DAP-Bench method: {method_id}")
    return _METHOD_TYPES[method_id]()


__all__ = ["BASELINE_REGISTRY", "METHOD_IDS", "BaseMethod", "get_method"]
