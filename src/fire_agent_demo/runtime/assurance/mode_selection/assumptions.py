"""Fixed extraction of plan-level assumptions from existing structured facts."""

from __future__ import annotations

from dataclasses import replace

from ..contracts import PlanVersion
from ..contracts.common import stable_hash
from ..graph import ACTAHGraph
from ..invalidation import InvalidationPropagationResult
from .contracts import GlobalAssumptionAnalysis, GlobalPlanAssumption


_FIXED_ASSUMPTIONS = (
    ("MISSION_OBJECTIVE", "mission objective remains valid", True),
    ("OPERATING_AREA", "primary operating area remains accessible", True),
    ("POLICY_BUNDLE", "required authority/policy bundle remains applicable", True),
    ("ESSENTIAL_RESOURCE", "essential resource class remains available", True),
    ("TASK_SCOPE", "target population/task scope remains valid", False),
    ("ROUTE_TOPOLOGY", "core route topology remains usable", True),
    ("ACTION_CATALOG", "current action catalog remains compatible", True),
)


class GlobalAssumptionAnalyzer:
    def analyze(
        self,
        *,
        propagation_result: InvalidationPropagationResult,
        graph: ACTAHGraph,
        plan_version: PlanVersion,
    ) -> GlobalAssumptionAnalysis:
        event = propagation_result.event
        payload = event.payload
        explicit_type = str(payload.get("global_assumption_type") or "").upper()
        global_scope = bool(
            payload.get("global_scope") or payload.get("scope") == "GLOBAL"
        )
        subject = event.subject_id.upper()
        statuses = {key: "VALID" for key, _, _ in _FIXED_ASSUMPTIONS}

        if plan_version.verification_status in {"INVALID", "REVOKED"}:
            statuses["MISSION_OBJECTIVE"] = "INVALID"
        if explicit_type in statuses:
            statuses[explicit_type] = str(
                payload.get("assumption_status") or event.new_status or "UNKNOWN"
            ).upper()
        if event.event_type == "RESOURCE_VERSION_CHANGED":
            if "POLICY" in subject:
                statuses["POLICY_BUNDLE"] = "UNKNOWN"
            elif "ACTION_CATALOG" in subject or "CATALOG" in subject:
                statuses["ACTION_CATALOG"] = "UNKNOWN"
            else:
                statuses["ESSENTIAL_RESOURCE"] = "UNKNOWN"
        if event.event_type == "RULE_SUPERSEDED" and global_scope:
            statuses["POLICY_BUNDLE"] = "INVALID"
        if event.event_type in {"STATE_CHANGED", "HARD_BLOCK_ACTIVATED"}:
            if global_scope and any(token in subject for token in ("ROUTE", "ACCESS")):
                statuses["ROUTE_TOPOLOGY"] = "INVALID"
            if global_scope and any(token in subject for token in ("AREA", "ZONE")):
                statuses["OPERATING_AREA"] = "INVALID"
        compatible = payload.get("compatible")
        if compatible is True:
            for key, value in tuple(statuses.items()):
                if value == "UNKNOWN":
                    statuses[key] = "VALID"
        elif compatible is False:
            for key, value in tuple(statuses.items()):
                if value == "UNKNOWN":
                    statuses[key] = "INVALID"

        assumptions = tuple(
            GlobalPlanAssumption(
                assumption_id=f"GASSUME_{key}",
                assumption_type=description,
                source="PlanVersion/ACTAH/AssuranceChangeEvent",
                status=statuses[key],
                is_hard=is_hard,
                affected_by_event_types=tuple(
                    sorted(
                        {
                            event.event_type
                            if statuses[key] != "VALID"
                            else "RESOURCE_VERSION_CHANGED"
                        }
                    )
                ),
                supporting_dependency_ids=(),
            )
            for key, description, is_hard in _FIXED_ASSUMPTIONS
        )
        failed = tuple(
            item.assumption_id for item in assumptions if item.status == "INVALID"
        )
        uncertain = tuple(
            item.assumption_id
            for item in assumptions
            if item.status in {"UNKNOWN", "CONFLICTED"}
        )
        complete = bool(
            propagation_result.dependency_completeness_assumption_satisfied
            and graph.plan_version_id == plan_version.plan_version_id
        )
        draft = GlobalAssumptionAnalysis(
            assumptions=assumptions,
            failed_assumption_ids=failed,
            uncertain_assumption_ids=uncertain,
            analysis_complete=complete,
            analysis_hash="",
        )
        return replace(draft, analysis_hash=stable_hash(draft.semantic_dict()))


__all__ = ["GlobalAssumptionAnalyzer"]
