"""Extract explicit action preconditions and deterministic state bindings."""

from __future__ import annotations

from ..enums import DependencyCriticality, SourceClassification
from .common import ExtractionContext, make_candidate, text


class PreconditionsExtractor:
    name = "preconditions_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        states_by_id = {
            str(item.get("state_id") or item.get("entity_id")): item
            for item in context.source_bundle.state_records
            if item.get("state_id") or item.get("entity_id")
        }
        for step in context.steps:
            action_id = str(step["action_id"])
            action = context.catalog.get(action_id, {})
            values = [item for item in action.get("preconditions", [])]
            group_key = (
                f"PRECONDITION_AND:{step['step_id']}" if len(values) > 1 else None
            )
            for index, raw in enumerate(values):
                record = raw if isinstance(raw, dict) else {"precondition": raw}
                source_id = text(
                    record.get("precondition_id")
                    or record.get("id")
                    or record.get("precondition")
                    or record.get("state_id")
                    or record.get("entity_id")
                )
                if source_id is None:
                    source_id = f"PRECONDITION:{action_id}:{index}"
                hard = bool(record.get("hard", True))
                satisfied = record.get("satisfied")
                status = (
                    "VALID"
                    if satisfied is True
                    else "INVALID"
                    if satisfied is False
                    else "UNKNOWN"
                )
                result.append(
                    make_candidate(
                        context,
                        extractor_name=self.name,
                        extractor_version=self.version,
                        source_record=record,
                        source_contract_type="ActionPrecondition",
                        source_record_id=source_id,
                        dependency_type="PRECONDITION",
                        dependency_source_id=source_id,
                        relation_type="REQUIRES",
                        source_node_type="PRECONDITION",
                        plan_step_id=str(step["step_id"]),
                        action_id=action_id,
                        logical_group_key=group_key,
                        logical_operator="AND" if group_key else "NONE",
                        is_hard=hard,
                        criticality=(
                            DependencyCriticality.CRITICAL.value
                            if hard
                            else DependencyCriticality.MEDIUM.value
                        ),
                        candidate_confidence=1.0 if satisfied is not None else None,
                        authority_level="action_catalog_precondition",
                        source_classification=SourceClassification.AUTHORITATIVE.value,
                        candidate_source_version=text(record.get("source_version")),
                        snapshot_id=context.plan.based_on_snapshot_id,
                        proposed_status=status,
                    )
                )
                state_ref = text(record.get("state_id") or record.get("entity_id"))
                if state_ref and state_ref in states_by_id:
                    state = states_by_id[state_ref]
                    stale = (
                        bool(state.get("is_stale"))
                        or str(state.get("freshness")).lower() == "stale"
                    )
                    conflicted = bool(
                        state.get("unresolved_conflict") or state.get("conflicts_with")
                    )
                    state_status = (
                        "CONFLICTED" if conflicted else "UNKNOWN" if stale else "VALID"
                    )
                    result.append(
                        make_candidate(
                            context,
                            extractor_name=self.name,
                            extractor_version=self.version,
                            source_record=state,
                            source_contract_type="StateSnapshotPreconditionBinding",
                            source_record_id=state_ref,
                            dependency_type="STATE",
                            dependency_source_id=state_ref,
                            relation_type="SATISFIES",
                            source_node_type="DYNAMIC_STATE",
                            plan_step_id=str(step["step_id"]),
                            action_id=action_id,
                            logical_group_key=group_key,
                            logical_operator="AND" if group_key else "NONE",
                            is_hard=hard,
                            criticality=(
                                DependencyCriticality.CRITICAL.value
                                if hard
                                else DependencyCriticality.MEDIUM.value
                            ),
                            candidate_confidence=state.get("confidence"),
                            authority_level=text(state.get("source")) or "state_source",
                            source_classification=SourceClassification.AUTHORITATIVE.value,
                            valid_from=text(
                                state.get("observed_at") or state.get("timestamp")
                            ),
                            valid_until=text(state.get("valid_until")),
                            candidate_source_version=text(state.get("source_version")),
                            snapshot_id=context.plan.based_on_snapshot_id,
                            proposed_status=state_status,
                            provenance_extra={"satisfies_precondition_id": source_id},
                        )
                    )
        return tuple(result)


__all__ = ["PreconditionsExtractor"]
