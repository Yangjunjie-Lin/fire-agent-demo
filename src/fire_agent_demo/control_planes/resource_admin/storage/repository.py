from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_admin.models import Asset, BundleRecord, QualityIssue, Relation, ReviewRecord


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)


def _decode_row(row: sqlite3.Row | None, *fields: str) -> dict[str, Any] | None:
    if row is None:
        return None
    result = dict(row)
    for field in fields:
        value = result.get(field)
        if isinstance(value, str):
            try:
                result[field] = json.loads(value)
            except json.JSONDecodeError:
                pass
    return result


class ResourceAdminRepository:
    def __init__(self, connection: sqlite3.Connection):
        self.connection = connection

    def transaction(self):
        return self.connection

    def add_asset(self, asset: Asset) -> None:
        values = asdict(asset)
        metadata = values.pop("metadata")
        values["metadata_json"] = canonical_json(metadata)
        values["formal_eligible"] = int(bool(values["formal_eligible"]))
        columns = list(values)
        self.connection.execute(
            f"INSERT INTO assets ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            [values[column] for column in columns],
        )

    def add_relation(self, relation: Relation) -> None:
        values = asdict(relation)
        provenance = values.pop("provenance")
        values["provenance_json"] = canonical_json(provenance)
        columns = list(values)
        self.connection.execute(
            f"INSERT INTO relations ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            [values[column] for column in columns],
        )

    def add_review(self, review: ReviewRecord) -> None:
        values = asdict(review)
        raw = values.pop("raw")
        values["raw_json"] = canonical_json(raw)
        values["approved_for_ingestion"] = int(bool(values["approved_for_ingestion"]))
        values["stale_in_latest_run"] = int(bool(values["stale_in_latest_run"]))
        columns = list(values)
        self.connection.execute(
            f"INSERT INTO reviews ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            [values[column] for column in columns],
        )

    def add_bundle(self, bundle: BundleRecord) -> None:
        values = asdict(bundle)
        manifest = values.pop("manifest")
        values["manifest_json"] = canonical_json(manifest)
        for key in ("formal_resource_eligible", "allow_unreviewed_assets", "require_triples"):
            values[key] = int(bool(values[key]))
        columns = list(values)
        self.connection.execute(
            f"INSERT INTO bundles ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            [values[column] for column in columns],
        )

    def add_bundle_member(self, bundle_id: str, asset_id: str, member_type: str) -> None:
        self.connection.execute(
            "INSERT OR IGNORE INTO bundle_members(bundle_id,asset_id,member_type) VALUES (?,?,?)",
            (bundle_id, asset_id, member_type),
        )

    def add_quality_issue(self, issue: QualityIssue) -> None:
        values = asdict(issue)
        details = values.pop("details")
        values["details_json"] = canonical_json(details)
        columns = list(values)
        self.connection.execute(
            f"INSERT OR IGNORE INTO quality_issues ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            [values[column] for column in columns],
        )

    def add_experiment(self, record: dict[str, Any]) -> None:
        columns = ("run_id", "execution_class", "status", "bundle_id", "resource_bundle_sha256", "runtime_config_sha256", "dataset_sha256", "method_id", "output_path", "manifest_json")
        payload = {**record, "manifest_json": canonical_json(record.get("manifest") or {})}
        self.connection.execute(
            f"INSERT OR REPLACE INTO experiments ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            [payload.get(column) for column in columns],
        )

    def add_index_build(self, record: dict[str, Any]) -> None:
        columns = ("build_id", "schema_version", "source_tree_sha", "started_at", "finished_at", "status", "asset_count", "relation_count", "quality_issue_count", "source_fingerprints_json", "warnings_json", "resource_admin_index_sha256", "build_mode", "ephemeral_index", "reusable_by_later_processes")
        payload = dict(record)
        payload["source_fingerprints_json"] = canonical_json(payload.pop("source_fingerprints", {}))
        payload["warnings_json"] = canonical_json(payload.pop("warnings", []))
        payload["ephemeral_index"] = int(bool(payload.get("ephemeral_index")))
        payload["reusable_by_later_processes"] = int(
            bool(payload.get("reusable_by_later_processes", True))
        )
        self.connection.execute(
            f"INSERT OR REPLACE INTO index_builds ({','.join(columns)}) VALUES ({','.join('?' for _ in columns)})",
            [payload.get(column) for column in columns],
        )

    def get_asset(self, asset_id: str) -> dict[str, Any] | None:
        return _decode_row(self.connection.execute("SELECT * FROM assets WHERE asset_id=?", (asset_id,)).fetchone(), "metadata_json")

    def list_assets(self, *, asset_type: str | None = None, resource_layer: str | None = None, review_status: str | None = None) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[str] = []
        for column, value in (("asset_type", asset_type), ("resource_layer", resource_layer), ("review_status", review_status)):
            if value is not None:
                clauses.append(f"{column}=?")
                params.append(value)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.connection.execute(f"SELECT * FROM assets{where} ORDER BY asset_id", params).fetchall()
        return [_decode_row(row, "metadata_json") or {} for row in rows]

    def list_relations(self, *, asset_id: str | None = None) -> list[dict[str, Any]]:
        if asset_id:
            rows = self.connection.execute("SELECT * FROM relations WHERE source_asset_id=? OR target_asset_id=? ORDER BY relation_id", (asset_id, asset_id)).fetchall()
        else:
            rows = self.connection.execute("SELECT * FROM relations ORDER BY relation_id").fetchall()
        return [_decode_row(row, "provenance_json") or {} for row in rows]

    def list_quality_issues(self, *, severity: str | None = None, asset_id: str | None = None) -> list[dict[str, Any]]:
        clauses, params = [], []
        if severity:
            clauses.append("severity=?"); params.append(severity)
        if asset_id:
            clauses.append("(asset_id=? OR related_asset_id=?)"); params.extend((asset_id, asset_id))
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = self.connection.execute(f"SELECT * FROM quality_issues{where} ORDER BY severity,issue_id", params).fetchall()
        return [_decode_row(row, "details_json") or {} for row in rows]

    def list_reviews(self, status: str | None = None) -> list[dict[str, Any]]:
        if status:
            rows = self.connection.execute("SELECT * FROM reviews WHERE status=? ORDER BY review_item_id", (status,)).fetchall()
        else:
            rows = self.connection.execute("SELECT * FROM reviews ORDER BY review_item_id").fetchall()
        return [_decode_row(row, "raw_json") or {} for row in rows]

    def list_bundles(self) -> list[dict[str, Any]]:
        return [_decode_row(row, "manifest_json") or {} for row in self.connection.execute("SELECT * FROM bundles ORDER BY bundle_id").fetchall()]

    def list_experiments(self) -> list[dict[str, Any]]:
        return [_decode_row(row, "manifest_json") or {} for row in self.connection.execute("SELECT * FROM experiments ORDER BY run_id").fetchall()]

    def bundle_members(self, bundle_id: str | None = None) -> list[dict[str, Any]]:
        if bundle_id:
            rows = self.connection.execute("SELECT * FROM bundle_members WHERE bundle_id=? ORDER BY asset_id,member_type", (bundle_id,)).fetchall()
        else:
            rows = self.connection.execute("SELECT * FROM bundle_members ORDER BY bundle_id,asset_id,member_type").fetchall()
        return [dict(row) for row in rows]

    def latest_build(self) -> dict[str, Any] | None:
        return _decode_row(self.connection.execute("SELECT * FROM index_builds ORDER BY finished_at DESC,build_id DESC LIMIT 1").fetchone(), "source_fingerprints_json", "warnings_json")

    def counts(self) -> dict[str, int]:
        names = ("assets", "relations", "reviews", "bundles", "bundle_members", "quality_issues", "experiments")
        return {name: int(self.connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0]) for name in names}

    def canonical_fingerprint(self) -> str:
        payload: dict[str, list[dict[str, Any]]] = {}
        fields = {
            "assets": ("created_at", "updated_at"),
            "relations": ("created_at",),
            "quality_issues": ("detected_at",),
            "reviews": (), "bundles": (), "bundle_members": (), "experiments": (),
        }
        for table, excluded in fields.items():
            rows = [dict(row) for row in self.connection.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()]
            payload[table] = [{k: v for k, v in row.items() if k not in excluded} for row in rows]
        return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
