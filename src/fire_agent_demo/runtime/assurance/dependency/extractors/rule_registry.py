"""Extract only structured rule applicability, support, block and conflict facts."""

from __future__ import annotations

from ..enums import CandidateStatus, DependencyCriticality, SourceClassification
from .common import (
    ExtractionContext,
    make_candidate,
    source_version,
    string_values,
    text,
)


class RuleRegistryExtractor:
    name = "rule_registry_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        selected = {str(step.get("action_id")) for step in context.steps}
        explicit = {
            (
                str(item.get("dependency_source_id")),
                str(item.get("action_id")),
                str(item.get("relation_type")),
            )
            for item in context.source_bundle.explicit_dependencies
            if item.get("dependency_type") == "RULE"
        }
        for rule in context.source_bundle.rule_registry:
            rule_id = text(rule.get("rule_id") or rule.get("id"))
            if rule_id is None:
                continue
            atomic = (
                rule.get("atomic_rule")
                if isinstance(rule.get("atomic_rule"), dict)
                else {}
            )
            source = (
                atomic.get("source") if isinstance(atomic.get("source"), dict) else {}
            )
            authority = text(rule.get("authority") or source.get("authority"))
            review = str(
                rule.get("review_status") or atomic.get("review_status") or ""
            ).lower()
            applicability = (
                rule.get("applicability")
                if isinstance(rule.get("applicability"), dict)
                else {}
            )
            invalid = bool(
                rule.get("expired")
                or rule.get("superseded_by")
                or applicability.get("applicable") is False
                or review in {"rejected", "invalid"}
            )
            conflicted = bool(
                rule.get("conflict_status") in {"unresolved", "contradicted"}
            )
            base_status = (
                "CONFLICTED" if conflicted else "INVALID" if invalid else "VALID"
            )
            classification = (
                SourceClassification.AUTHORITATIVE.value
                if authority
                and review in {"reviewed", "verified", "approved", "accepted"}
                else SourceClassification.CANDIDATE_ONLY.value
            )
            targets: list[tuple[str, str]] = []
            for action_id in string_values(
                rule.get("supports") or rule.get("supported_action_ids")
            ):
                targets.append((action_id, "SUPPORTS"))
            for action_id in string_values(
                rule.get("contradicts") or rule.get("contradicted_action_ids")
            ):
                targets.append((action_id, "CONTRADICTS"))
            for action_id in string_values(
                rule.get("prohibited_actions") or atomic.get("prohibited_actions")
            ):
                targets.append((action_id, "BLOCKS"))
            target = text(rule.get("target_action_id") or rule.get("bound_action_id"))
            if target and not targets:
                relation = (
                    "BLOCKS"
                    if str(rule.get("stance")).lower() in {"blocks", "prohibits"}
                    else "SUPPORTS"
                )
                targets.append((target, relation))
            group = (
                rule.get("logical_group")
                if isinstance(rule.get("logical_group"), dict)
                else {}
            )
            group_key = text(group.get("key") or rule.get("logical_group_key"))
            operator = str(
                group.get("operator") or rule.get("logical_operator") or "NONE"
            ).upper()
            for action_id, relation in targets:
                if (
                    action_id not in selected
                    and action_id not in context.source_bundle.aliases
                ):
                    classification_for_candidate = (
                        SourceClassification.UNAVAILABLE.value
                    )
                else:
                    classification_for_candidate = classification
                for step in context.steps_for_action(
                    context.source_bundle.aliases.get(action_id, action_id)
                ):
                    if (rule_id, str(step["action_id"]), relation) in explicit:
                        continue
                    relation_status = (
                        "CONFLICTED" if relation == "CONTRADICTS" else base_status
                    )
                    hard = bool(
                        rule.get("is_hard")
                        or atomic.get("priority") == "critical"
                        or relation in {"BLOCKS", "CONTRADICTS"}
                    )
                    result.append(
                        make_candidate(
                            context,
                            extractor_name=self.name,
                            extractor_version=self.version,
                            source_record=rule,
                            source_contract_type="RuleRegistry",
                            source_record_id=rule_id,
                            dependency_type="RULE",
                            dependency_source_id=rule_id,
                            relation_type=relation,
                            source_node_type="RULE",
                            plan_step_id=str(step["step_id"]),
                            action_id=str(step["action_id"]),
                            logical_group_key=(
                                group_key
                                if group_key
                                else f"NOT:RULE:{rule_id}:{step['step_id']}"
                                if relation == "BLOCKS"
                                else None
                            ),
                            logical_operator=(
                                operator
                                if group_key
                                else "NOT"
                                if relation == "BLOCKS"
                                else "NONE"
                            ),
                            is_hard=hard,
                            criticality=(
                                DependencyCriticality.CRITICAL.value
                                if hard
                                else DependencyCriticality.HIGH.value
                            ),
                            candidate_confidence=rule.get("score")
                            or rule.get("authority_score"),
                            authority_level=authority,
                            source_classification=classification_for_candidate,
                            valid_from=text(
                                source.get("effective_from")
                                or rule.get("effective_date")
                            ),
                            valid_until=text(
                                source.get("effective_to")
                                or rule.get("effective_until")
                            ),
                            candidate_source_version=source_version(source | rule),
                            proposed_status=relation_status,
                            candidate_status=(
                                CandidateStatus.REQUIRES_REVIEW.value
                                if classification_for_candidate
                                != SourceClassification.AUTHORITATIVE.value
                                else CandidateStatus.EXTRACTED.value
                            ),
                            warnings=("rule_review_or_authority_incomplete",)
                            if classification_for_candidate
                            != SourceClassification.AUTHORITATIVE.value
                            else (),
                        )
                    )
        return tuple(result)


__all__ = ["RuleRegistryExtractor"]
