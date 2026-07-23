"""Extract only explicitly action/precondition-linked state records."""

from __future__ import annotations

from ..enums import DependencyCriticality, SourceClassification
from .common import (
    ExtractionContext,
    confidence,
    make_candidate,
    source_version,
    string_values,
    text,
)


class StateSnapshotExtractor:
    name = "state_snapshot_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        explicit = {
            (
                str(item.get("dependency_source_id")),
                str(item.get("action_id")),
                str(item.get("relation_type")),
            )
            for item in context.source_bundle.explicit_dependencies
            if item.get("dependency_type") == "STATE"
        }
        precondition_entities: dict[str, set[str]] = {}
        for action_id, action in context.catalog.items():
            precondition_entities[action_id] = {
                str(item.get("state_id") or item.get("entity_id"))
                for item in action.get("preconditions", [])
                if isinstance(item, dict)
                and (item.get("state_id") or item.get("entity_id"))
            }
        for state in context.source_bundle.state_records:
            state_id = text(
                state.get("state_id")
                or state.get("observation_id")
                or state.get("entity_id")
            )
            if state_id is None:
                continue
            supports = set(
                string_values(
                    state.get("supports") or state.get("supported_action_ids")
                )
            )
            contradicts = set(
                string_values(
                    state.get("contradicts") or state.get("contradicted_action_ids")
                )
            )
            target = text(state.get("target_action_id") or state.get("bound_action_id"))
            if target:
                supports.add(target)
            entity_id = text(state.get("entity_id"))
            for action_id, entities in precondition_entities.items():
                if state_id in entities or (entity_id and entity_id in entities):
                    supports.add(action_id)
            if not supports and not contradicts:
                continue
            stale = (
                bool(state.get("is_stale"))
                or str(state.get("freshness")).lower() == "stale"
            )
            conflicted = bool(
                state.get("unresolved_conflict") or state.get("conflicts_with")
            )
            rejected = str(state.get("review_status") or "").lower() in {
                "rejected",
                "invalid",
            }
            status = (
                "CONFLICTED"
                if conflicted
                else "INVALID"
                if rejected
                else "UNKNOWN"
                if stale
                else "VALID"
            )
            provenance = (
                state.get("provenance")
                if isinstance(state.get("provenance"), dict)
                else {}
            )
            authority = (
                text(state.get("source") or provenance.get("source")) or "state_source"
            )
            group = (
                state.get("logical_group")
                if isinstance(state.get("logical_group"), dict)
                else {}
            )
            group_key = text(group.get("key") or state.get("logical_group_key"))
            operator = str(
                group.get("operator") or state.get("logical_operator") or "NONE"
            ).upper()
            threshold = (
                group.get("threshold")
                if isinstance(group.get("threshold"), dict)
                else None
            )
            for relation, action_ids in (
                ("SUPPORTS", supports),
                ("CONTRADICTS", contradicts),
            ):
                for raw_action_id in sorted(action_ids):
                    action_id = context.source_bundle.aliases.get(
                        raw_action_id, raw_action_id
                    )
                    for step in context.steps_for_action(action_id):
                        if (state_id, action_id, relation) in explicit:
                            continue
                        relation_status = (
                            "CONFLICTED" if relation == "CONTRADICTS" else status
                        )
                        hard = bool(
                            state.get("is_hard")
                            or context.catalog.get(action_id, {}).get("critical")
                            or action_id in context.normalized.mandatory_actions
                        )
                        result.append(
                            make_candidate(
                                context,
                                extractor_name=self.name,
                                extractor_version=self.version,
                                source_record=state,
                                source_contract_type="StateSnapshotOrRegistry",
                                source_record_id=state_id,
                                dependency_type="STATE",
                                dependency_source_id=state_id,
                                relation_type=relation,
                                source_node_type="DYNAMIC_STATE",
                                plan_step_id=str(step["step_id"]),
                                action_id=action_id,
                                logical_group_key=group_key,
                                logical_operator=operator if group_key else "NONE",
                                threshold_spec=threshold,
                                is_hard=hard,
                                criticality=(
                                    DependencyCriticality.CRITICAL.value
                                    if hard
                                    else DependencyCriticality.MEDIUM.value
                                ),
                                candidate_confidence=confidence(
                                    state, "confidence", "source_reliability", "score"
                                ),
                                authority_level=authority,
                                source_classification=SourceClassification.AUTHORITATIVE.value,
                                valid_from=text(
                                    state.get("observed_at") or state.get("timestamp")
                                ),
                                valid_until=text(state.get("valid_until")),
                                candidate_source_version=source_version(state),
                                snapshot_id=text(state.get("snapshot_id"))
                                or context.plan.based_on_snapshot_id,
                                proposed_status=relation_status,
                                warnings=("stale_state",) if stale else (),
                            )
                        )
        return tuple(result)


__all__ = ["StateSnapshotExtractor"]
