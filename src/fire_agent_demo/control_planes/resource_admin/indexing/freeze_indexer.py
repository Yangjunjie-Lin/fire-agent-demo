from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_admin.indexing.path_policy import (
    is_resource_admin_generated_output,
)
from fire_agent_demo.control_planes.resource_admin.models import Asset, QualityIssue


SHA_RE = r"[0-9a-fA-F]{40,64}"


class FreezeIndexer:
    """Index explicit structured freeze evidence without inferring strong links."""

    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root).resolve()

    def index(
        self,
        roots: Iterable[Path],
        *,
        known_bundles: dict[str, str | None],
        known_run_ids: set[str],
    ) -> tuple[list[Asset], list[dict[str, Any]], list[QualityIssue]]:
        candidates: set[Path] = set()
        for root in roots:
            root = Path(root).resolve()
            if not root.exists():
                continue
            if root.is_file():
                candidates.add(root)
                continue
            candidates.update(root.glob("*/reports/*freeze*.md"))
            candidates.update(root.glob("*/**/reports/*freeze*.md"))
            candidates.update(root.glob("*/manifests/*.json"))
            candidates.update(root.glob("*/**/manifests/*.json"))
            if root.name.startswith("freeze_"):
                candidates.update(root.rglob("*.json"))
                candidates.update(root.rglob("*.md"))
            else:
                for directory in root.glob("freeze_*"):
                    candidates.update(directory.rglob("*.json"))
                    candidates.update(directory.rglob("*.md"))

        candidates = {
            path
            for path in candidates
            if not is_resource_admin_generated_output(
                path,
                repo_root=self.repo_root,
            )
        }

        assets: dict[str, Asset] = {}
        hints: list[dict[str, Any]] = []
        bundle_by_sha = {
            str(sha): bundle_id for bundle_id, sha in known_bundles.items() if sha
        }
        for path in sorted(candidates, key=lambda item: item.as_posix()):
            structured = self._structured(path)
            report_id = "report:" + hashlib.sha256(
                self._relative(path).encode("utf-8")
            ).hexdigest()[:24]
            file_sha = hashlib.sha256(path.read_bytes()).hexdigest()
            assets[report_id] = Asset(
                report_id, "evaluation_report", title=path.name,
                source_path=self._relative(path), sha256=file_sha,
                content_fingerprint=file_sha,
                metadata={"path": self._relative(path), "structured_fields": structured},
            )
            if not structured.get("is_freeze_record"):
                continue
            freeze_key = f"{self._relative(path)}:{structured.get('validated_head') or file_sha}"
            freeze_id = "freeze:" + hashlib.sha256(freeze_key.encode("utf-8")).hexdigest()[:24]
            assets[freeze_id] = Asset(
                freeze_id, "freeze_snapshot", title=path.stem,
                review_status=str(structured.get("formal_freeze_status") or "recorded"),
                source_path=self._relative(path), version=str(structured.get("validated_head") or ""),
                sha256=file_sha, content_fingerprint=hashlib.sha256(
                    json.dumps(structured, sort_keys=True).encode("utf-8")
                ).hexdigest(), formal_eligible=bool(structured.get("formal_freeze_status") in {True, "completed", "passed", "frozen"}),
                metadata=structured,
            )
            hints.append({
                "source": freeze_id, "type": "PRODUCES_REPORT", "target": report_id,
                "provenance": {"path": self._relative(path), "mapping": "freeze report path"},
            })
            bundle_id = structured.get("bundle_id")
            bundle_sha = structured.get("resource_bundle_sha256")
            target_bundle = (
                str(bundle_id) if bundle_id in known_bundles
                else bundle_by_sha.get(str(bundle_sha)) if bundle_sha else None
            )
            if target_bundle:
                hints.append({
                    "source": freeze_id, "type": "FREEZES", "target": target_bundle,
                    "provenance": {"path": self._relative(path), "field": "resource bundle ID/SHA"},
                })
            run_id = structured.get("run_id")
            if run_id and str(run_id) in known_run_ids:
                hints.append({
                    "source": freeze_id, "type": "FREEZES", "target": str(run_id),
                    "provenance": {"path": self._relative(path), "field": "run_id"},
                })
        return sorted(assets.values(), key=lambda item: item.asset_id), hints, []

    def _structured(self, path: Path) -> dict[str, Any]:
        if path.suffix.lower() == ".json":
            try:
                raw = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return {"is_freeze_record": False}
            if not isinstance(raw, dict):
                return {"is_freeze_record": False}
            status = raw.get("formal_freeze_status") or raw.get("freeze_status")
            return {
                "is_freeze_record": status is not None,
                "validated_head": raw.get("validated_source_head") or raw.get("commit_sha") or raw.get("source_commit_sha"),
                "branch": raw.get("branch"),
                "timestamp": raw.get("timestamp") or raw.get("generated_at"),
                "test_status": raw.get("test_status"),
                "resource_bundle_sha256": raw.get("resource_bundle_sha256"),
                "runtime_config_sha256": raw.get("runtime_config_sha256"),
                "dataset_sha256": raw.get("dataset_sha256"),
                "formal_freeze_status": status,
                "bundle_id": raw.get("bundle_id") or raw.get("resource_bundle_id"),
                "run_id": raw.get("run_id"),
                "report_path": self._relative(path),
            }
        text = path.read_text(encoding="utf-8")
        head = self._match(text, rf"Validated source HEAD(?: SHA)?[^\n]*?({SHA_RE})")
        return {
            "is_freeze_record": bool(head),
            "validated_head": head,
            "branch": self._match(text, r"\|\s*Branch\s*\|\s*`?([^`|\n]+)"),
            "timestamp": self._match(text, r"\|\s*(?:Timestamp|Generated at)\s*\|\s*`?([^`|\n]+)"),
            "test_status": self._match(text, r"\|\s*(?:Full pytest|Test status)\s*\|\s*`?([^`|\n]+)"),
            "resource_bundle_sha256": self._match(text, rf"Resource Bundle SHA[^\n]*?({SHA_RE})"),
            "runtime_config_sha256": self._match(text, rf"Runtime Config SHA[^\n]*?({SHA_RE})"),
            "dataset_sha256": self._match(text, rf"Dataset SHA[^\n]*?({SHA_RE})"),
            "formal_freeze_status": self._match(text, r"Formal Freeze Status[^\n]*?([A-Za-z_-]+)"),
            "bundle_id": self._match(text, r"Resource Bundle ID\s*[:=|]\s*`?([A-Za-z0-9_.:-]+)"),
            "run_id": self._match(text, r"Run ID\s*[:=|]\s*`?([A-Za-z0-9_.:-]+)"),
            "report_path": self._relative(path),
        }

    @staticmethod
    def _match(text: str, pattern: str) -> str | None:
        match = re.search(pattern, text, re.IGNORECASE)
        return match.group(1).strip() if match else None

    def _relative(self, path: Path) -> str:
        try:
            return path.relative_to(self.repo_root).as_posix()
        except ValueError:
            return path.as_posix()
