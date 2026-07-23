"""Extract plan-version-scoped HITL requirements and receipts."""

from __future__ import annotations

from ..enums import CandidateStatus, DependencyCriticality, SourceClassification
from .common import ExtractionContext, make_candidate, string_values, text


class HITLExtractor:
    name = "hitl_extractor"
    version = "1.0.0"

    def extract(self, context: ExtractionContext):
        result = []
        statuses: dict[str, tuple[str, str | None, str | None]] = {}
        for receipt in context.source_bundle.hitl_receipts:
            receipt_version = text(
                receipt.get("receipt_sha256") or receipt.get("receipt_schema_version")
            )
            valid_until = text(receipt.get("valid_until") or receipt.get("expires_at"))
            for key, status in (
                ("approved_confirmation_ids", "approved"),
                ("rejected_confirmation_ids", "rejected"),
                ("pending_confirmation_ids", "pending"),
            ):
                for identifier in string_values(receipt.get(key)):
                    statuses[identifier] = (status, receipt_version, valid_until)
        requirements = list(context.source_bundle.hitl_requirements)
        known = {
            str(item.get("confirmation_id") or item.get("id"))
            for item in requirements
            if item.get("confirmation_id") or item.get("id")
        }
        for step in context.steps:
            action = context.catalog.get(str(step["action_id"]), {})
            for confirmation_id in string_values(action.get("confirmation_ids")):
                if confirmation_id not in known:
                    requirements.append(
                        {
                            "confirmation_id": confirmation_id,
                            "action_ids": [step["action_id"]],
                            "status": "pending",
                            "source": "action_catalog.confirmation_ids",
                        }
                    )
        for requirement in requirements:
            confirmation_id = text(
                requirement.get("confirmation_id") or requirement.get("id")
            )
            if confirmation_id is None:
                continue
            status, receipt_version, receipt_valid_until = statuses.get(
                confirmation_id,
                (str(requirement.get("status") or "pending").lower(), None, None),
            )
            proposed = (
                "VALID"
                if status in {"approved", "confirmed", "completed"}
                else "INVALID"
                if status in {"rejected", "denied", "expired"}
                else "UNKNOWN"
            )
            action_ids = string_values(
                requirement.get("action_ids") or requirement.get("action_id")
            )
            scopes = [
                step
                for action_id in action_ids
                for step in context.steps_for_action(
                    context.source_bundle.aliases.get(action_id, action_id)
                )
            ]
            if not scopes:
                scopes = [None]
            group_key = text(requirement.get("logical_group_key"))
            operator = str(requirement.get("logical_operator") or "NONE").upper()
            for step in scopes:
                result.append(
                    make_candidate(
                        context,
                        extractor_name=self.name,
                        extractor_version=self.version,
                        source_record={
                            "requirement": requirement,
                            "status": status,
                            "receipt_version": receipt_version,
                        },
                        source_contract_type="HITLRequirementAndReceipt",
                        source_record_id=confirmation_id,
                        dependency_type="CONFIRMATION",
                        dependency_source_id=confirmation_id,
                        # Prompt 4's frozen compatibility matrix admits
                        # HUMAN_CONFIRMATION -> CONFIRMS -> ACTION. The
                        # lifecycle state remains UNKNOWN/INVALID until the
                        # receipt resolves; relation type is not approval.
                        relation_type="CONFIRMS",
                        source_node_type="HUMAN_CONFIRMATION",
                        target_node_type="ACTION" if step else "ASSURANCE_CERTIFICATE",
                        plan_step_id=str(step["step_id"]) if step else None,
                        action_id=str(step["action_id"]) if step else None,
                        logical_group_key=group_key,
                        logical_operator=operator if group_key else "NONE",
                        is_hard=True,
                        criticality=DependencyCriticality.CRITICAL.value,
                        candidate_confidence=1.0 if proposed != "UNKNOWN" else None,
                        authority_level="human_confirmation_gate",
                        source_classification=SourceClassification.AUTHORITATIVE.value,
                        valid_from=text(requirement.get("valid_from")),
                        valid_until=receipt_valid_until
                        or text(requirement.get("expires_at")),
                        candidate_source_version=receipt_version,
                        snapshot_id=context.plan.based_on_snapshot_id,
                        proposed_status=proposed,
                        candidate_status=(
                            CandidateStatus.REQUIRES_REVIEW.value
                            if proposed == "UNKNOWN"
                            else CandidateStatus.EXTRACTED.value
                        ),
                        warnings=(f"confirmation_{status}",)
                        if proposed != "VALID"
                        else (),
                    )
                )
        return tuple(result)


__all__ = ["HITLExtractor"]
