from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_admin.constants import ID_FIELDS, INDEXED_JSONL_FILES
from fire_agent_demo.control_planes.resource_admin.models import Asset, QualityIssue
from fire_agent_demo.control_planes.resource_admin.storage.repository import canonical_json


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def stable_issue_id(issue_type: str, asset_id: str | None, related: str | None = None) -> str:
    key = canonical_json([issue_type, asset_id, related])
    return "issue:" + sha256_bytes(key.encode("utf-8"))[:24]


def record_id(record: dict[str, Any], asset_type: str) -> str | None:
    for field in ID_FIELDS.get(asset_type, ("id",)):
        value = record.get(field)
        if value is not None and str(value).strip():
            return str(value).strip()
    return None


class AssetIndexer:
    def __init__(self, repo_root: Path):
        self.repo_root = repo_root

    def index(self, roots: Iterable[Path]) -> tuple[list[Asset], list[dict[str, Any]], list[QualityIssue]]:
        assets: dict[str, Asset] = {}
        relation_hints: list[dict[str, Any]] = []
        issues: list[QualityIssue] = []
        seen_ids: dict[str, str] = {}
        for root in sorted({Path(item).resolve() for item in roots}, key=lambda item: item.as_posix()):
            if not root.is_dir():
                continue
            for path in sorted(root.rglob("*.jsonl"), key=lambda item: item.as_posix()):
                asset_type = INDEXED_JSONL_FILES.get(path.name)
                if not asset_type:
                    continue
                layer = "Normative Rule Context" if "Normative Rule Context" in path.as_posix() else "Knowledge-Evidence Context" if "Knowledge-Evidence Context" in path.as_posix() else None
                for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
                    if not line.strip():
                        continue
                    try:
                        raw = json.loads(line)
                    except json.JSONDecodeError as exc:
                        raise ValueError(f"malformed JSONL: {path}:{line_no}: {exc.msg}") from exc
                    if not isinstance(raw, dict):
                        raise ValueError(f"JSONL record must be an object: {path}:{line_no}")
                    asset_id = record_id(raw, asset_type)
                    if not asset_id:
                        asset_id = f"missing:{sha256_bytes(canonical_json(raw).encode('utf-8'))[:20]}"
                        issues.append(QualityIssue(stable_issue_id("missing_asset_id", asset_id), "missing_asset_id", "critical", asset_id, f"{asset_type} record has no stable ID", details={"path": self._relative(path), "line": line_no}))
                    if asset_id in seen_ids:
                        issue_type = {"rule": "duplicate_rule_id", "evidence_chunk": "duplicate_chunk_id", "kg_triple": "duplicate_triple_id"}.get(asset_type, "duplicate_asset_id")
                        issues.append(QualityIssue(stable_issue_id(issue_type, asset_id, self._relative(path)), issue_type, "critical", asset_id, f"duplicate asset ID {asset_id}", details={"first_path": seen_ids[asset_id], "duplicate_path": self._relative(path), "line": line_no}))
                        continue
                    seen_ids[asset_id] = self._relative(path)
                    digest = sha256_bytes(canonical_json(raw).encode("utf-8"))
                    review_status = str(raw.get("review_status") or raw.get("approval_status") or "missing").lower()
                    source_id = str(raw.get("source_id") or "").strip() or None
                    title = raw.get("title") or raw.get("name") or raw.get("rule_statement") or raw.get("text") or asset_id
                    assets[asset_id] = Asset(
                        asset_id=asset_id,
                        asset_type=asset_type,
                        resource_layer=layer,
                        title=str(title)[:240],
                        review_status=review_status,
                        source_path=self._relative(path),
                        source_id=source_id,
                        language=str(raw.get("language")) if raw.get("language") else None,
                        jurisdiction=str(raw.get("jurisdiction")) if raw.get("jurisdiction") else None,
                        version=str(raw.get("version")) if raw.get("version") else None,
                        sha256=digest,
                        content_fingerprint=digest,
                        formal_eligible=review_status in {"approved", "adjudicated", "verified", "reviewed", "accepted"},
                        metadata=raw,
                    )
                    if source_id:
                        source_asset_id = source_id
                        if source_asset_id not in assets:
                            source_digest = sha256_bytes(source_id.encode("utf-8"))
                            assets[source_asset_id] = Asset(source_asset_id, "source", layer, source_id, "unknown", self._relative(path), sha256=source_digest, content_fingerprint=source_digest, metadata={"derived_from_explicit_source_id": True})
                        relation_hints.append({"source": asset_id, "type": "DERIVED_FROM", "target": source_asset_id, "provenance": {"field": "source_id", "path": self._relative(path), "line": line_no}})
                    chunk_id = raw.get("source_chunk_id") or raw.get("chunk_id") if asset_type == "kg_triple" else raw.get("source_chunk_id")
                    if chunk_id and str(chunk_id) != asset_id:
                        if asset_type in {"rule", "safety_constraint", "sop_template"}:
                            relation_hints.append({"source": str(chunk_id), "type": "SUPPORTS", "target": asset_id, "provenance": {"field": "source_chunk_id", "path": self._relative(path), "line": line_no}})
                        elif asset_type == "kg_triple":
                            relation_hints.append({"source": asset_id, "type": "DERIVED_FROM", "target": str(chunk_id), "confidence": raw.get("confidence"), "review_status": review_status, "provenance": {"field": "source_chunk_id", "path": self._relative(path), "line": line_no}})
                    if asset_type == "kg_triple":
                        for field in ("head_entity_id", "tail_entity_id"):
                            if raw.get(field):
                                relation_hints.append({"source": asset_id, "type": "CONNECTS", "target": str(raw[field]), "confidence": raw.get("confidence"), "provenance": {"field": field, "path": self._relative(path), "line": line_no}})
        return sorted(assets.values(), key=lambda item: item.asset_id), relation_hints, sorted(issues, key=lambda item: item.issue_id)

    def _relative(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.repo_root).as_posix()
        except ValueError:
            return path.resolve().as_posix()
