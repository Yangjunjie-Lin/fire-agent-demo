from __future__ import annotations

from collections import defaultdict

from fire_agent_demo.control_planes.resource_admin.indexing.asset_indexer import stable_issue_id
from fire_agent_demo.control_planes.resource_admin.models import Asset, QualityIssue, Relation, ReviewRecord


class QualityScanner:
    """Deterministic, read-only checks over indexed projections."""

    def scan(self, assets: list[Asset], relations: list[Relation], reviews: list[ReviewRecord], initial: list[QualityIssue]) -> list[QualityIssue]:
        issues = {item.issue_id: item for item in initial}
        related = defaultdict(list)
        for relation in relations:
            related[relation.source_asset_id].append(relation)
            related[relation.target_asset_id].append(relation)
        for asset in assets:
            raw = asset.metadata
            if asset.asset_type not in {
                "source", "dataset", "runtime_config", "resource_bundle",
                "experiment_run", "evaluation_report", "freeze_snapshot",
                "dynamic_state_schema", "dynamic_state_field",
                "dynamic_state_snapshot", "dynamic_policy", "review_item",
                "reviewer", "review_decision", "action_definition",
                "scenario_type", "risk_tag",
            } and not asset.source_id:
                self._add(issues, "missing_source_id", "medium", asset.asset_id, "asset has no source_id")
            if asset.asset_type in {"rule", "safety_constraint", "sop_template", "kg_triple"} and asset.review_status in {None, "", "missing"}:
                self._add(issues, "missing_review_status", "high", asset.asset_id, "asset has no review status")
            elif asset.review_status in {"candidate", "unreviewed", "draft", "pending", "unknown", "missing"} and asset.asset_type in {"rule", "safety_constraint", "sop_template", "kg_triple"}:
                self._add(issues, "unreviewed_asset", "info", asset.asset_id, f"asset review status is {asset.review_status}")
            if asset.asset_type == "evidence_chunk" and not str(raw.get("text") or raw.get("evidence_text") or "").strip():
                self._add(issues, "missing_evidence_text", "high", asset.asset_id, "evidence chunk text is empty")
            if asset.asset_type == "rule" and not str(raw.get("rule_statement") or raw.get("statement") or "").strip():
                self._add(issues, "empty_rule_statement", "high", asset.asset_id, "rule statement is empty")
            if asset.asset_type in {"rule", "safety_constraint", "sop_template"} and not any(rel.relation_type == "SUPPORTS" for rel in related[asset.asset_id]):
                self._add(issues, "rule_without_evidence", "medium", asset.asset_id, "rule-like asset has no explicit evidence relation")
            if asset.asset_type == "evidence_chunk" and not asset.source_id:
                self._add(issues, "evidence_without_source", "medium", asset.asset_id, "evidence has no source")
            if asset.asset_type == "kg_triple" and not any(rel.relation_type == "DERIVED_FROM" for rel in related[asset.asset_id]):
                self._add(issues, "triple_without_chunk", "high", asset.asset_id, "triple has no explicit source chunk")
        for review in reviews:
            if review.stale_in_latest_run:
                self._add(issues, "stale_review_item", "low", review.review_item_id, "review item is stale in latest run")
            if not review.candidate_id:
                self._add(issues, "orphan_review_item", "medium", review.review_item_id, "review item has no candidate_id")
        return sorted(issues.values(), key=lambda item: item.issue_id)

    @staticmethod
    def _add(issues: dict[str, QualityIssue], issue_type: str, severity: str, asset_id: str, message: str) -> None:
        issue = QualityIssue(stable_issue_id(issue_type, asset_id), issue_type, severity, asset_id, message)
        issues[issue.issue_id] = issue
