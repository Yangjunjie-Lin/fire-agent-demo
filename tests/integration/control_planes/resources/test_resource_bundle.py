from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

from fire_agent_demo.shared.paths import REPO_ROOT

SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.shared.resources import (  # noqa: E402
    build_resource_manifest,
    load_resource_bundle,
    validate_resource_bundle,
)
from fire_agent_demo.shared.resources.fingerprint import (  # noqa: E402
    fingerprint_files,
    fingerprint_resource_bundle,
    normalize_relative_path,
)
from fire_agent_demo.shared.resources.loader import (  # noqa: E402
    load_resource_bundle_config,
    parse_resource_bundle_config,
)


DEFAULT_CONFIG = REPO_ROOT / "configs" / "resources" / "default_v1.yaml"


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def _minimal_bundle_yaml(
    tmp: Path,
    *,
    allow_unreviewed: bool = True,
    rule_dir: str | None = None,
    knowledge_dir: str | None = None,
    require_triples: bool = False,
) -> Path:
    rules = tmp / "rules"
    knowledge = tmp / "knowledge"
    rules.mkdir(parents=True, exist_ok=True)
    knowledge.mkdir(parents=True, exist_ok=True)

    _write_jsonl(
        rules / "stable_rules.jsonl",
        [
            {
                "rule_id": "RULE_OK_1",
                "rule_statement": "疏散通道应保持畅通",
                "review_status": "approved",
            }
        ],
    )
    _write_jsonl(rules / "safety_constraints.jsonl", [])
    _write_jsonl(rules / "sop_templates.jsonl", [])
    _write_jsonl(
        knowledge / "evidence_chunks.jsonl",
        [
            {
                "chunk_id": "CHK_1",
                "text": "商场疏散通道不得占用",
                "review_status": "approved",
            }
        ],
    )
    _write_jsonl(
        knowledge / "triples.jsonl",
        [
            {
                "triple_id": "T1",
                "head": "疏散通道",
                "relation": "要求",
                "tail": "保持畅通",
                "source_chunk_id": "CHK_1",
                "review_status": "approved",
            }
        ],
    )

    payload = {
        "schema_version": "fireagent-resource-bundle-v1",
        "bundle_id": "test_bundle_v1",
        "description": "test",
        "rule_layer": {
            "enabled": True,
            "directory": rule_dir or "rules",
            "stable_rules_file": "stable_rules.jsonl",
            "safety_constraints_file": "safety_constraints.jsonl",
            "sop_templates_file": "sop_templates.jsonl",
            "top_k": 5,
        },
        "knowledge_layer": {
            "enabled": True,
            "directory": knowledge_dir or "knowledge",
            "evidence_file_candidates": [
                "evidence_chunks.jsonl",
                "chunks.jsonl",
                "kg_evidence_chunks.jsonl",
            ],
            "triple_file_candidates": ["triples.jsonl", "kg_triples.jsonl"],
            "top_k": 5,
            "require_triples": require_triples,
        },
        "dynamic_layer": {
            "enabled": True,
            "default_backend": "none",
            "allow_case_snapshot": True,
            "allow_cli_snapshot": True,
            "allow_default_mock": False,
        },
        "cache": {
            "preload_at_experiment_start": True,
            "immutable_during_run": True,
            "verify_fingerprint_before_run": True,
        },
        "safety": {
            "real_world_execution_allowed": False,
            "allow_runtime_asset_mutation": False,
            "allow_unreviewed_assets": allow_unreviewed,
        },
    }
    config_path = tmp / "bundle.yaml"
    config_path.write_text(
        yaml.safe_dump(payload, allow_unicode=True, sort_keys=False),
        encoding="utf-8",
    )
    return config_path


class TestResourceBundle(unittest.TestCase):
    def test_default_schema_ok(self):
        config = load_resource_bundle_config(DEFAULT_CONFIG, repo_root=REPO_ROOT)
        self.assertEqual(config.schema_version, "fireagent-resource-bundle-v1")
        self.assertEqual(config.bundle_id, "fireagent_resources_default_v1")
        validate_resource_bundle(
            yaml.safe_load(DEFAULT_CONFIG.read_text(encoding="utf-8"))
        )

    def test_default_bundle_loads(self):
        bundle = load_resource_bundle(DEFAULT_CONFIG, repo_root=REPO_ROOT)
        self.assertGreater(len(bundle.rule_records), 0)
        self.assertGreater(len(bundle.evidence_chunks), 0)
        self.assertIn("resource_bundle_sha256", bundle.manifest)
        self.assertIn("actual_review_status", bundle.manifest)
        self.assertIn("review_policy", bundle.manifest)
        self.assertEqual(
            bundle.manifest["review_status"],
            bundle.manifest["actual_review_status"],
        )
        self.assertEqual(
            bundle.manifest["schema_version"], "fireagent-resource-manifest-v1"
        )

    def test_missing_4a_directory_fails(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp, rule_dir="missing_rules")
            with self.assertRaises(ValueError) as ctx:
                load_resource_bundle(config_path, repo_root=tmp)
            self.assertIn("Normative Rule Context", str(ctx.exception))

    def test_missing_evidence_fails(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp)
            (tmp / "knowledge" / "evidence_chunks.jsonl").unlink()
            with self.assertRaises(ValueError) as ctx:
                load_resource_bundle(config_path, repo_root=tmp)
            self.assertIn("evidence", str(ctx.exception).lower())

    def test_duplicate_rule_ids_fail(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp)
            _write_jsonl(
                tmp / "rules" / "stable_rules.jsonl",
                [
                    {
                        "rule_id": "DUP",
                        "rule_statement": "规则一",
                        "review_status": "approved",
                    },
                    {
                        "rule_id": "DUP",
                        "rule_statement": "规则二",
                        "review_status": "approved",
                    },
                ],
            )
            with self.assertRaises(ValueError) as ctx:
                load_resource_bundle(config_path, repo_root=tmp)
            self.assertIn("duplicate", str(ctx.exception).lower())

    def test_duplicate_chunk_ids_fail(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp)
            _write_jsonl(
                tmp / "knowledge" / "evidence_chunks.jsonl",
                [
                    {"chunk_id": "CHK_DUP", "text": "文本一"},
                    {"chunk_id": "CHK_DUP", "text": "文本二"},
                ],
            )
            with self.assertRaises(ValueError) as ctx:
                load_resource_bundle(config_path, repo_root=tmp)
            self.assertIn("duplicate", str(ctx.exception).lower())

    def test_same_content_same_sha(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp)
            first = load_resource_bundle(config_path, repo_root=tmp)
            second = load_resource_bundle(config_path, repo_root=tmp)
            self.assertEqual(
                first.manifest["resource_bundle_sha256"],
                second.manifest["resource_bundle_sha256"],
            )
            rebuilt = build_resource_manifest(first)
            self.assertEqual(
                rebuilt["resource_bundle_sha256"],
                first.manifest["resource_bundle_sha256"],
            )

    def test_content_change_different_sha(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp)
            before = load_resource_bundle(config_path, repo_root=tmp)
            evidence = tmp / "knowledge" / "evidence_chunks.jsonl"
            _write_jsonl(
                evidence,
                [
                    {
                        "chunk_id": "CHK_1",
                        "text": "商场疏散通道不得占用（已修订）",
                    }
                ],
            )
            after = load_resource_bundle(config_path, repo_root=tmp)
            self.assertNotEqual(
                before.manifest["resource_bundle_sha256"],
                after.manifest["resource_bundle_sha256"],
            )

    def test_path_separator_independence(self):
        files = {
            "data/processed/4A_cag_rules/stable_rules.jsonl": REPO_ROOT
            / "data"
            / "processed"
            / "4A_cag_rules"
            / "stable_rules.jsonl",
            r"data\processed\4A_cag_rules\safety_constraints.jsonl": REPO_ROOT
            / "data"
            / "processed"
            / "4A_cag_rules"
            / "safety_constraints.jsonl",
        }
        left = fingerprint_files(
            {
                normalize_relative_path(key): path
                for key, path in files.items()
            }
        )
        right = fingerprint_files(
            {
                key.replace("\\", "/"): path
                for key, path in files.items()
            }
        )
        self.assertEqual(left, right)

        payload = {
            "bundle_id": "x",
            "paths": ["data/processed/a", "data/processed/b"],
        }
        config_sha_a, bundle_sha_a = fingerprint_resource_bundle(
            config_payload=payload,
            file_sha256=left,
        )
        config_sha_b, bundle_sha_b = fingerprint_resource_bundle(
            config_payload=payload,
            file_sha256={key.replace("\\", "/"): value for key, value in left.items()},
        )
        self.assertEqual(config_sha_a, config_sha_b)
        self.assertEqual(bundle_sha_a, bundle_sha_b)

    def test_dangling_triples_reported(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp)
            _write_jsonl(
                tmp / "knowledge" / "triples.jsonl",
                [
                    {
                        "triple_id": "T_DANGLING",
                        "head": "A",
                        "relation": "rel",
                        "tail": "B",
                        "source_chunk_id": "CHK_MISSING",
                        "review_status": "approved",
                    }
                ],
            )
            bundle = load_resource_bundle(config_path, repo_root=tmp)
            dangling = bundle.validation_report.get("dangling_triples") or []
            self.assertTrue(dangling)
            self.assertEqual(dangling[0]["triple_id"], "T_DANGLING")
            self.assertIn("CHK_MISSING", dangling[0]["missing_chunk_ids"])
            warnings = bundle.validation_report.get("warnings") or []
            self.assertTrue(any("dangling" in str(item).lower() for item in warnings))

    def test_unreviewed_assets_rejected_when_disallowed(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp, allow_unreviewed=False)
            _write_jsonl(
                tmp / "rules" / "stable_rules.jsonl",
                [
                    {
                        "rule_id": "RULE_CAND",
                        "rule_statement": "候选规则",
                        "review_status": "candidate",
                    }
                ],
            )
            with self.assertRaises(ValueError) as ctx:
                load_resource_bundle(config_path, repo_root=tmp)
            self.assertIn("unreviewed", str(ctx.exception).lower())

    def test_missing_review_status_rejected_when_disallowed(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(tmp, allow_unreviewed=False)
            _write_jsonl(
                tmp / "rules" / "stable_rules.jsonl",
                [
                    {
                        "rule_id": "RULE_NO_STATUS",
                        "rule_statement": "无审核字段的规则视为未审核",
                    }
                ],
            )
            _write_jsonl(
                tmp / "knowledge" / "triples.jsonl",
                [
                    {
                        "triple_id": "T_NO_STATUS",
                        "head": "疏散通道",
                        "relation": "要求",
                        "tail": "保持畅通",
                        "source_chunk_id": "CHK_1",
                    }
                ],
            )
            with self.assertRaises(ValueError) as ctx:
                load_resource_bundle(config_path, repo_root=tmp)
            self.assertIn("unreviewed", str(ctx.exception).lower())

    def test_formal_resource_eligible_requires_strict_policy_and_triples(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(
                tmp,
                allow_unreviewed=False,
                require_triples=True,
            )
            bundle = load_resource_bundle(config_path, repo_root=tmp)
            self.assertEqual(bundle.manifest["actual_review_status"], "approved_only")
            self.assertEqual(bundle.manifest["review_status"], "approved_only")
            self.assertEqual(bundle.manifest["review_policy"], "approved_only")
            self.assertTrue(bundle.manifest["formal_resource_eligible"])

    def test_formal_resource_eligible_requires_require_triples(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _minimal_bundle_yaml(
                tmp,
                allow_unreviewed=False,
                require_triples=False,
            )
            bundle = load_resource_bundle(config_path, repo_root=tmp)
            self.assertEqual(bundle.manifest["actual_review_status"], "approved_only")
            self.assertEqual(bundle.manifest["review_policy"], "approved_only")
            self.assertFalse(bundle.manifest["formal_resource_eligible"])


if __name__ == "__main__":
    unittest.main()
