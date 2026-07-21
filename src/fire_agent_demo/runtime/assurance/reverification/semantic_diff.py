"""Deterministic semantic change analysis over old/new assurance bundles."""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Callable

from ..contracts.common import stable_hash, utc_iso
from .contracts import AssuranceBundle, AssuranceSemanticDiff
from .fingerprints import (
    action_instance_fingerprint,
    dependency_fingerprint,
    dependency_match_key,
    ordering_context_fingerprint,
)


class AssuranceSemanticDiffAnalyzer:
    """Compare authority-bearing semantics rather than record IDs or JSON text."""

    def __init__(
        self,
        *,
        clock: Callable[[], Any] = lambda: "1970-01-01T00:00:00+00:00",
    ) -> None:
        self.clock = clock

    def analyze(
        self,
        *,
        old_bundle: AssuranceBundle,
        new_bundle: AssuranceBundle,
        invalidation_result: Any | None = None,
    ) -> AssuranceSemanticDiff:
        created_at = utc_iso(self.clock())
        old_steps = {
            str(step["action_id"]): step for step in old_bundle.plan_version.plan_steps
        }
        new_steps = {
            str(step["action_id"]): step for step in new_bundle.plan_version.plan_steps
        }
        old_action_ids = [
            str(step["action_id"]) for step in old_bundle.plan_version.plan_steps
        ]
        new_action_ids = [
            str(step["action_id"]) for step in new_bundle.plan_version.plan_steps
        ]
        duplicate_actions = {
            action_id
            for action_id in set(old_action_ids + new_action_ids)
            if old_action_ids.count(action_id) > 1
            or new_action_ids.count(action_id) > 1
        }
        unchanged_steps: list[tuple[str, str]] = []
        modified_steps: list[tuple[str, str]] = []
        reordered_steps: list[tuple[str, str]] = []
        for action_id in sorted(set(old_steps) & set(new_steps)):
            old_step = old_steps[action_id]
            new_step = new_steps[action_id]
            old_action = action_instance_fingerprint(
                old_bundle.plan_version,
                action_id,
                old_bundle.dependencies,
                action_catalog_version=old_bundle.action_catalog_version,
            )
            new_action = action_instance_fingerprint(
                new_bundle.plan_version,
                action_id,
                new_bundle.dependencies,
                action_catalog_version=new_bundle.action_catalog_version,
            )
            old_order = ordering_context_fingerprint(old_bundle.plan_version, action_id)
            new_order = ordering_context_fingerprint(new_bundle.plan_version, action_id)
            pair = (str(old_step["step_id"]), str(new_step["step_id"]))
            if action_id in duplicate_actions:
                continue
            if old_action != new_action:
                modified_steps.append(pair)
            if old_order != new_order:
                reordered_steps.append(pair)
            if old_action == new_action and old_order == new_order:
                unchanged_steps.append(pair)

        old_dependencies: dict[tuple[str, ...], list[Any]] = defaultdict(list)
        new_dependencies: dict[tuple[str, ...], list[Any]] = defaultdict(list)
        for dependency in old_bundle.dependencies:
            old_dependencies[dependency_match_key(dependency)].append(dependency)
        for dependency in new_bundle.dependencies:
            new_dependencies[dependency_match_key(dependency)].append(dependency)
        unchanged_dependencies: list[tuple[str, str]] = []
        modified_dependencies: list[tuple[str, str]] = []
        status_changed: set[str] = set()
        version_changed: set[str] = set()
        temporal_changed: set[str] = set()
        ambiguous_dependency_keys: set[str] = set()
        for key in sorted(set(old_dependencies) & set(new_dependencies)):
            old_items = old_dependencies[key]
            new_items = new_dependencies[key]
            if len(old_items) != 1 or len(new_items) != 1:
                ambiguous_dependency_keys.add("DEPENDENCY_KEY:" + stable_hash(key)[:16])
                continue
            old_dependency = old_items[0]
            new_dependency = new_items[0]
            pair = (old_dependency.dependency_id, new_dependency.dependency_id)
            if dependency_fingerprint(old_dependency) == dependency_fingerprint(
                new_dependency
            ):
                unchanged_dependencies.append(pair)
            else:
                modified_dependencies.append(pair)
            if old_dependency.current_status != new_dependency.current_status:
                status_changed.add(new_dependency.dependency_id)
            if (
                old_dependency.source_version != new_dependency.source_version
                or old_dependency.provenance.get("source_hash")
                != new_dependency.provenance.get("source_hash")
            ):
                version_changed.add(new_dependency.dependency_id)
            if (
                old_dependency.valid_from != new_dependency.valid_from
                or old_dependency.valid_until != new_dependency.valid_until
            ):
                temporal_changed.add(new_dependency.dependency_id)

        old_only_dependency_keys = set(old_dependencies) - set(new_dependencies)
        new_only_dependency_keys = set(new_dependencies) - set(old_dependencies)
        removed_dependency_ids = sorted(
            item.dependency_id
            for key in old_only_dependency_keys
            for item in old_dependencies[key]
        )
        added_dependency_ids = sorted(
            item.dependency_id
            for key in new_only_dependency_keys
            for item in new_dependencies[key]
        )
        context_changes: set[str] = set()
        comparisons = {
            "SNAPSHOT": old_bundle.snapshot_id != new_bundle.snapshot_id,
            "POLICY_BUNDLE": old_bundle.policy_bundle_version
            != new_bundle.policy_bundle_version,
            "RESOURCE_BUNDLE": old_bundle.resource_bundle_hash
            != new_bundle.resource_bundle_hash,
            "VERIFIER_VERSIONS": old_bundle.verifier_versions
            != new_bundle.verifier_versions,
            "ACTION_CATALOG": old_bundle.action_catalog_version
            != new_bundle.action_catalog_version,
            "HITL_CONTEXT": old_bundle.confirmation_context
            != new_bundle.confirmation_context,
            "DEPENDENCY_COMPLETENESS": old_bundle.dependency_completeness_assumption_satisfied
            != new_bundle.dependency_completeness_assumption_satisfied,
        }
        context_changes.update(key for key, changed in comparisons.items() if changed)

        obligation_ids = set(old_bundle.obligation_verdicts) | set(
            new_bundle.obligation_verdicts
        )
        unchanged_obligations = sorted(
            item
            for item in obligation_ids
            if old_bundle.obligation_verdicts.get(item)
            == new_bundle.obligation_verdicts.get(item)
            and item in old_bundle.obligation_verdicts
            and item in new_bundle.obligation_verdicts
        )
        changed_obligations = sorted(set(obligation_ids) - set(unchanged_obligations))
        confirmation_ids = set(old_bundle.confirmation_context) | set(
            new_bundle.confirmation_context
        )
        unchanged_confirmations = sorted(
            item
            for item in confirmation_ids
            if old_bundle.confirmation_context.get(item)
            == new_bundle.confirmation_context.get(item)
            and item in old_bundle.confirmation_context
            and item in new_bundle.confirmation_context
        )
        changed_confirmations = sorted(
            set(confirmation_ids) - set(unchanged_confirmations)
        )
        unchanged_resources = (
            []
            if {
                "POLICY_BUNDLE",
                "RESOURCE_BUNDLE",
                "VERIFIER_VERSIONS",
                "ACTION_CATALOG",
            }
            & context_changes
            else ["VERIFICATION_CONTEXT"]
        )
        changed_resources = sorted(
            {"POLICY_BUNDLE", "RESOURCE_BUNDLE", "VERIFIER_VERSIONS", "ACTION_CATALOG"}
            & context_changes
        )

        invalidated_certificate_ids: set[str] = {
            item.certificate_id
            for item in old_bundle.certificates
            if item.verification_status == "REVOKED" or item.revoked_at is not None
        }
        invalidated_objects: set[str] = set()
        if invalidation_result is not None:
            invalidated_certificate_ids.update(
                getattr(invalidation_result, "revoked_certificate_ids", ())
            )
            invalidated_certificate_ids.update(
                getattr(invalidation_result, "recheck_required_certificate_ids", ())
            )
            invalidated_objects.update(
                f"DEPENDENCY:{item}"
                for item in getattr(
                    invalidation_result, "invalidated_dependency_ids", ()
                )
            )
            invalidated_objects.update(
                f"ACTION:{item}"
                for item in getattr(invalidation_result, "affected_action_ids", ())
            )

        unchanged_action_ids = {
            action_id
            for action_id in set(old_steps) & set(new_steps)
            if (
                str(old_steps[action_id]["step_id"]),
                str(new_steps[action_id]["step_id"]),
            )
            in unchanged_steps
        }
        unchanged_certificate_candidates = sorted(
            certificate.certificate_id
            for certificate in old_bundle.certificates
            if certificate.certificate_id not in invalidated_certificate_ids
            and certificate.verification_status == "VERIFIED"
            and (
                certificate.action_id in unchanged_action_ids
                or certificate.certificate_type == "PLAN"
                and old_bundle.plan_version.plan_version_id
                == new_bundle.plan_version.plan_version_id
                and not modified_steps
                and not reordered_steps
                and not context_changes
            )
        )
        structurally_changed_objects = {
            f"STEP:{new_id}" for _, new_id in reordered_steps
        }
        semantically_changed_objects = {
            f"STEP:{new_id}" for _, new_id in modified_steps
        } | {f"DEPENDENCY:{new_id}" for _, new_id in modified_dependencies}
        new_objects = {
            *(
                f"STEP:{new_steps[item]['step_id']}"
                for item in set(new_steps) - set(old_steps)
            ),
            *(f"DEPENDENCY:{item}" for item in added_dependency_ids),
        }
        removed_objects = {
            *(
                f"STEP:{old_steps[item]['step_id']}"
                for item in set(old_steps) - set(new_steps)
            ),
            *(f"DEPENDENCY:{item}" for item in removed_dependency_ids),
        }
        unchanged_objects = {
            *(f"STEP:{new_id}" for _, new_id in unchanged_steps),
            *(f"DEPENDENCY:{new_id}" for _, new_id in unchanged_dependencies),
        }
        unknown_objects = set(ambiguous_dependency_keys) | {
            f"ACTION:{item}" for item in duplicate_actions
        }
        if new_bundle.graph.graph_completeness_status.value != "COMPLETE":
            unknown_objects.add("GRAPH_COMPLETENESS")
        diff_complete = not unknown_objects
        core = {
            "old_plan_version_id": old_bundle.plan_version.plan_version_id,
            "new_plan_version_id": new_bundle.plan_version.plan_version_id,
            "old_graph_fingerprint": old_bundle.graph.fingerprint(),
            "new_graph_fingerprint": new_bundle.graph.fingerprint(),
            "old_snapshot_id": old_bundle.snapshot_id,
            "new_snapshot_id": new_bundle.snapshot_id,
            "unchanged_step_pairs": tuple(sorted(unchanged_steps)),
            "modified_step_pairs": tuple(sorted(modified_steps)),
            "reordered_step_pairs": tuple(sorted(reordered_steps)),
            "added_step_ids": tuple(
                sorted(
                    str(new_steps[item]["step_id"])
                    for item in set(new_steps) - set(old_steps)
                )
            ),
            "removed_step_ids": tuple(
                sorted(
                    str(old_steps[item]["step_id"])
                    for item in set(old_steps) - set(new_steps)
                )
            ),
            "unchanged_dependency_pairs": tuple(sorted(unchanged_dependencies)),
            "modified_dependency_pairs": tuple(sorted(modified_dependencies)),
            "added_dependency_ids": tuple(added_dependency_ids),
            "removed_dependency_ids": tuple(removed_dependency_ids),
            "status_changed_dependency_ids": tuple(sorted(status_changed)),
            "version_changed_dependency_ids": tuple(sorted(version_changed)),
            "temporal_changed_dependency_ids": tuple(sorted(temporal_changed)),
            "unchanged_obligations": tuple(unchanged_obligations),
            "changed_obligations": tuple(changed_obligations),
            "unchanged_resources": tuple(unchanged_resources),
            "changed_resources": tuple(changed_resources),
            "unchanged_confirmations": tuple(unchanged_confirmations),
            "changed_confirmations": tuple(changed_confirmations),
            "unchanged_certificate_candidates": tuple(unchanged_certificate_candidates),
            "invalidated_certificate_ids": tuple(sorted(invalidated_certificate_ids)),
            "unchanged_objects": tuple(sorted(unchanged_objects)),
            "structurally_changed_objects": tuple(sorted(structurally_changed_objects)),
            "semantically_changed_objects": tuple(sorted(semantically_changed_objects)),
            "new_objects": tuple(sorted(new_objects)),
            "removed_objects": tuple(sorted(removed_objects)),
            "invalidated_objects": tuple(sorted(invalidated_objects)),
            "unknown_change_objects": tuple(sorted(unknown_objects)),
            "context_changes": tuple(sorted(context_changes)),
            "diff_complete": diff_complete,
            "created_at": created_at,
            "schema_version": "a-cham-assurance-semantic-diff-v1",
        }
        diff_id = f"ASEMDIFF_{stable_hash(core)[:24].upper()}"
        payload = {"diff_id": diff_id, **core, "semantic_diff_hash": ""}
        payload["semantic_diff_hash"] = stable_hash(
            {
                key: value
                for key, value in payload.items()
                if key != "semantic_diff_hash"
            }
        )
        return AssuranceSemanticDiff(**payload)


__all__ = ["AssuranceSemanticDiffAnalyzer"]
