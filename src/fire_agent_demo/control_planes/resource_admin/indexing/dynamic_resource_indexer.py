from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable

import yaml

from fire_agent_demo.control_planes.resource_admin.models import Asset, QualityIssue
from fire_agent_demo.control_planes.resource_admin.storage.repository import canonical_json


class DynamicResourceIndexer:
    """Index committed schemas, runtime policies, and explicit example snapshots."""

    def __init__(self, repo_root: Path):
        self.repo_root = Path(repo_root).resolve()

    def index(
        self, roots: Iterable[Path]
    ) -> tuple[list[Asset], list[dict[str, Any]], list[QualityIssue]]:
        assets: dict[str, Asset] = {}
        hints: list[dict[str, Any]] = []
        schemas_by_version: dict[str, str] = {}
        files: set[Path] = set()
        for root in roots:
            root = Path(root).resolve()
            if root.is_file():
                files.add(root)
            elif root.is_dir():
                files.update(root.rglob("*.json"))
                files.update(root.rglob("*.yaml"))
                files.update(root.rglob("*.yml"))

        for path in sorted(files, key=lambda item: item.as_posix()):
            raw = self._load(path)
            if not isinstance(raw, dict):
                continue
            if path.name.endswith(".schema.json") and raw.get("type") == "object":
                properties = raw.get("properties") if isinstance(raw.get("properties"), dict) else {}
                version_property = properties.get("schema_version") if isinstance(properties.get("schema_version"), dict) else {}
                schema_version = str(version_property.get("const") or raw.get("$id") or path.stem)
                schema_id = f"dynamic-schema:{schema_version}"
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                freshness_fields = sorted(
                    name for name in properties
                    if any(marker in name.lower() for marker in ("time", "fresh", "realtime", "age"))
                )
                assets[schema_id] = Asset(
                    schema_id, "dynamic_state_schema", "Operational State Context",
                    str(raw.get("title") or schema_version), "approved",
                    self._relative(path), version=schema_version, sha256=digest,
                    content_fingerprint=digest, formal_eligible=True,
                    metadata={
                        "schema_version": schema_version,
                        "required_fields": list(raw.get("required") or []),
                        "field_definitions": properties,
                        "freshness_related_fields": freshness_fields,
                        "status_enums": self._status_enums(properties),
                    },
                )
                schemas_by_version[schema_version] = schema_id
                for name, definition in sorted(properties.items()):
                    field_id = f"dynamic-field:{schema_version}:{name}"
                    assets[field_id] = Asset(
                        field_id, "dynamic_state_field", "Operational State Context", name, "approved",
                        self._relative(path), parent_asset_id=schema_id,
                        content_fingerprint=hashlib.sha256(
                            canonical_json(definition).encode("utf-8")
                        ).hexdigest(), formal_eligible=True,
                        metadata={"field_name": name, "definition": definition},
                    )
                    hints.append({
                        "source": schema_id, "type": "DEFINES", "target": field_id,
                        "provenance": {"path": self._relative(path), "field": f"properties.{name}"},
                    })

        for path in sorted(files, key=lambda item: item.as_posix()):
            raw = self._load(path)
            if not isinstance(raw, dict):
                continue
            version = str(raw.get("schema_version") or "")
            if version in schemas_by_version and not path.name.endswith(".schema.json"):
                file_sha = hashlib.sha256(path.read_bytes()).hexdigest()
                snapshot_id = "dynamic-snapshot:" + file_sha[:24]
                assets[snapshot_id] = Asset(
                    snapshot_id, "dynamic_state_snapshot", "Operational State Context",
                    str(raw.get("source") or path.stem), "example",
                    self._relative(path), version=version, sha256=file_sha,
                    content_fingerprint=hashlib.sha256(canonical_json(raw).encode("utf-8")).hexdigest(),
                    metadata={"example_only": True, **raw},
                )
                hints.append({
                    "source": snapshot_id, "type": "CONFORMS_TO",
                    "target": schemas_by_version[version],
                    "provenance": {"path": self._relative(path), "field": "schema_version"},
                })
            if version == "fireagent-runtime-config-v1":
                policy_id = f"dynamic-policy:{raw.get('config_id') or path.stem}"
                safe_payload = {
                    "config_id": raw.get("config_id"), "retrieval": raw.get("retrieval"),
                    "risk": raw.get("risk"), "safe_router": raw.get("safe_router"),
                    "safety": raw.get("safety"), "execution": raw.get("execution"),
                }
                digest = hashlib.sha256(canonical_json(safe_payload).encode("utf-8")).hexdigest()
                assets[policy_id] = Asset(
                    policy_id, "dynamic_policy", "Operational State Context",
                    str(raw.get("description") or raw.get("config_id") or path.stem),
                    "approved", self._relative(path),
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                    content_fingerprint=digest, formal_eligible=True,
                    metadata=safe_payload,
                )
        return sorted(assets.values(), key=lambda item: item.asset_id), hints, []

    @staticmethod
    def _load(path: Path) -> Any:
        try:
            if path.suffix.lower() == ".json":
                return json.loads(path.read_text(encoding="utf-8"))
            return yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, ValueError, yaml.YAMLError):
            return None

    @staticmethod
    def _status_enums(properties: dict[str, Any]) -> dict[str, list[Any]]:
        return {
            name: list(definition["enum"])
            for name, definition in properties.items()
            if isinstance(definition, dict) and isinstance(definition.get("enum"), list)
        }

    def _relative(self, path: Path) -> str:
        try:
            return path.relative_to(self.repo_root).as_posix()
        except ValueError:
            return path.as_posix()
