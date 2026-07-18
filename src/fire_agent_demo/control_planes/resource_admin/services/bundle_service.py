from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import yaml

from fire_agent_demo.shared.resources.loader import load_resource_bundle, load_resource_bundle_config
from fire_agent_demo.shared.resources.manifest import build_resource_manifest
from fire_agent_demo.shared.resources.validation import validate_resource_bundle
from fire_agent_demo.control_planes.resource_admin.contracts import ContractValidator
from fire_agent_demo.control_planes.resource_admin.storage.repository import canonical_json


class BundleService:
    def __init__(self, repo_root: Path): self.repo_root = Path(repo_root).resolve()

    def validate(self, resource_config: Path | str) -> dict[str, Any]:
        path = self._resolve(resource_config)
        config = load_resource_bundle_config(path, repo_root=self.repo_root)
        bundle = load_resource_bundle(path, repo_root=self.repo_root, validate=False)
        manifest = build_resource_manifest(bundle)
        blocking_errors: list[str] = []
        try: validate_resource_bundle(bundle)
        except (ValueError, FileNotFoundError) as exc: blocking_errors.append(str(exc))
        validation = bundle.validation_report or {}
        rule_layer = validation.get("rule_layer") or {}
        knowledge = validation.get("knowledge_layer") or {}
        warnings = [*(rule_layer.get("warnings") or []), *(knowledge.get("warnings") or [])]
        return {
            "schema_version": "fireagent-resource-bundle-validation-v1",
            "bundle_id": config.bundle_id,
            "config_path": self._relative(path),
            "config_valid": True,
            "bundle_load_result": "success" if not blocking_errors or config.safety.allow_unreviewed_assets else "validation_failed",
            "valid_for_development": not blocking_errors or config.safety.allow_unreviewed_assets,
            "rule_count": len(bundle.rule_records),
            "evidence_count": len(bundle.evidence_chunks),
            "triple_count": len(bundle.kg_triples),
            "review_status": manifest.get("actual_review_status"),
            "dangling_triples": knowledge.get("dangling_triples") or [],
            "formal_eligibility": bool(manifest.get("formal_resource_eligible")),
            "resource_bundle_sha256": manifest.get("resource_bundle_sha256"),
            "bundle_config_sha256": manifest.get("bundle_config_sha256"),
            "blocking_errors": blocking_errors,
            "warnings": warnings,
            "manifest": manifest,
        }

    def compare(self, left: Path | str, right: Path | str) -> dict[str, Any]:
        left_result, right_result = self.validate(left), self.validate(right)
        left_bundle = load_resource_bundle(self._resolve(left), repo_root=self.repo_root, validate=False)
        right_bundle = load_resource_bundle(self._resolve(right), repo_root=self.repo_root, validate=False)
        def ids(records: list[dict[str, Any]], keys: tuple[str, ...]) -> set[str]:
            return {str(next((item[key] for key in keys if item.get(key)), "")) for item in records} - {""}
        groups = {
            "rules": (ids(left_bundle.rule_records, ("_record_id", "rule_id", "constraint_id", "sop_id", "template_id", "id")), ids(right_bundle.rule_records, ("_record_id", "rule_id", "constraint_id", "sop_id", "template_id", "id"))),
            "evidence": (ids(left_bundle.evidence_chunks, ("_chunk_id", "chunk_id", "id")), ids(right_bundle.evidence_chunks, ("_chunk_id", "chunk_id", "id"))),
            "triples": (ids(left_bundle.kg_triples, ("_triple_id", "triple_id", "id")), ids(right_bundle.kg_triples, ("_triple_id", "triple_id", "id"))),
        }
        changes = {}
        for name, (left_ids, right_ids) in groups.items():
            changes[f"added_{name}"] = sorted(right_ids - left_ids)
            changes[f"removed_{name}"] = sorted(left_ids - right_ids)
        left_config = left_bundle.config; right_config = right_bundle.config
        payload = {
            "schema_version": "fireagent-resource-bundle-diff-v1",
            "left": {key: left_result[key] for key in ("bundle_id", "config_path", "resource_bundle_sha256", "formal_eligibility")},
            "right": {key: right_result[key] for key in ("bundle_id", "config_path", "resource_bundle_sha256", "formal_eligibility")},
            **changes,
            "review_policy_differences": {"left_allow_unreviewed_assets": left_config.safety.allow_unreviewed_assets, "right_allow_unreviewed_assets": right_config.safety.allow_unreviewed_assets},
            "require_triples_differences": {"left": left_config.knowledge_layer.require_triples, "right": right_config.knowledge_layer.require_triples},
            "formal_eligibility_differences": left_result["formal_eligibility"] != right_result["formal_eligibility"],
            "sha_differences": left_result["resource_bundle_sha256"] != right_result["resource_bundle_sha256"],
        }
        payload["bundle_diff_sha256"] = hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()
        ContractValidator(self.repo_root).validate("bundle_diff.schema.json", payload)
        return payload

    def build_candidate(self, *, bundle_id: str, output: Path | str, approved_only: bool = True, require_triples: bool = True) -> dict[str, Any]:
        output_path = self._resolve(output)
        allowed = (self.repo_root / "outputs" / "resource_admin" / "candidate_bundles").resolve()
        try: output_path.relative_to(allowed)
        except ValueError as exc: raise ValueError(f"candidate bundle output must be under {allowed}") from exc
        payload = {
            "schema_version": "fireagent-resource-bundle-v1", "bundle_id": bundle_id,
            "description": "Generated candidate bundle; never copied into formal configuration automatically.",
            "rule_layer": {"enabled": True, "directory": "data/processed/4A_cag_rules", "stable_rules_file": "stable_rules.jsonl", "safety_constraints_file": "safety_constraints.jsonl", "sop_templates_file": "sop_templates.jsonl", "top_k": 5},
            "knowledge_layer": {"enabled": True, "directory": "data/processed/4B_fire_kg_graphrag", "evidence_file_candidates": ["evidence_chunks.jsonl", "chunks.jsonl", "kg_evidence_chunks.jsonl"], "triple_file_candidates": ["triples.jsonl", "kg_triples.jsonl"], "top_k": 5, "require_triples": bool(require_triples)},
            "dynamic_layer": {"enabled": True, "default_backend": "none", "allow_case_snapshot": True, "allow_cli_snapshot": True, "allow_default_mock": False},
            "cache": {"preload_at_experiment_start": True, "immutable_during_run": True, "verify_fingerprint_before_run": True},
            "safety": {"real_world_execution_allowed": False, "allow_runtime_asset_mutation": False, "allow_unreviewed_assets": not approved_only},
        }
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
        report = self.validate(output_path)
        report_path = output_path.with_suffix(".validation.json")
        report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True), encoding="utf-8")
        return {"output_path": self._relative(output_path), "validation_report_path": self._relative(report_path), "validation": report, "formal_config_modified": False, "git_committed": False}

    def _resolve(self, path: Path | str) -> Path:
        value = Path(path); return value.resolve() if value.is_absolute() else (self.repo_root / value).resolve()
    def _relative(self, path: Path) -> str:
        try: return path.relative_to(self.repo_root).as_posix()
        except ValueError: return path.as_posix()
