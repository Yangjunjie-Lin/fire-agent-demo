from __future__ import annotations

import ast
import hashlib
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.resource_admin.indexing.asset_indexer import stable_issue_id
from fire_agent_demo.control_planes.resource_admin.models import Asset, QualityIssue


def _literal_assignment(tree: ast.AST, name: str) -> Any:
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(target, ast.Name) and target.id == name for target in targets):
                try:
                    return ast.literal_eval(node.value)
                except (ValueError, TypeError):
                    return None
    return None


class ActionCatalogIndexer:
    """Read catalog constants without importing or executing Agent code."""

    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root).resolve()

    def index(
        self, existing_assets: list[Asset]
    ) -> tuple[list[Asset], list[dict[str, Any]], list[QualityIssue]]:
        brain_path = (
            self.repo_root
            / "src/fire_agent_demo/runtime/stages/decision/agent_brain/service.py"
        )
        if not brain_path.is_file():
            return [], [], []
        tree = ast.parse(brain_path.read_text(encoding="utf-8"), filename=str(brain_path))
        canonical = _literal_assignment(tree, "ACTION_CANONICAL_IDS") or {}
        assets: list[Asset] = []
        hints: list[dict[str, Any]] = []
        issues: list[QualityIssue] = []
        for action_id, title_key in sorted(canonical.items()):
            assets.append(Asset(
                str(action_id), "action_definition", title=str(title_key),
                review_status="deterministic_catalog",
                source_path=(
                    "src/fire_agent_demo/runtime/stages/decision/"
                    "agent_brain/service.py"
                ),
                content_fingerprint=hashlib.sha256(
                    f"{action_id}:{title_key}".encode("utf-8")
                ).hexdigest(), formal_eligible=True,
                metadata={
                    "action_id": action_id, "title_key": title_key,
                    "real_world_execution": False,
                    "source_constant": "ACTION_CANONICAL_IDS",
                },
            ))
        action_ids = {str(item) for item in canonical}
        for asset in existing_assets:
            if asset.asset_type not in {"rule", "safety_constraint"}:
                continue
            raw = asset.metadata
            explicit = (
                raw.get("action_ids")
                or raw.get("required_action_ids")
                or raw.get("blocked_action_ids")
            )
            if isinstance(explicit, str):
                explicit = [explicit]
            if not isinstance(explicit, list):
                issues.append(QualityIssue(
                    stable_issue_id("rule_without_action_binding", asset.asset_id),
                    "rule_without_action_binding", "info", asset.asset_id,
                    "rule-like asset has no explicit action ID binding; no relation inferred",
                ))
                continue
            relation_type = "BLOCKS" if asset.asset_type == "safety_constraint" else "REQUIRES"
            for action_id in sorted({str(item) for item in explicit}):
                if action_id in action_ids:
                    hints.append({
                        "source": asset.asset_id, "type": relation_type,
                        "target": action_id,
                        "provenance": {"field": "action_ids", "source_path": asset.source_path},
                    })
        return assets, hints, issues
