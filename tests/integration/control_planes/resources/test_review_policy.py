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

from fire_agent_demo.shared.resources.loader import load_resource_bundle  # noqa: E402
from fire_agent_demo.shared.resources.validation import (  # noqa: E402
    APPROVED_STATUSES,
    actual_review_status_from_counts,
    compute_review_counts,
    is_unreviewed_record,
    review_status_from_counts,
)


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n",
        encoding="utf-8",
    )


def _bundle_yaml(tmp: Path, *, allow_unreviewed: bool) -> Path:
    rules = tmp / "rules"
    knowledge = tmp / "knowledge"
    rules.mkdir(parents=True, exist_ok=True)
    knowledge.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": "fireagent-resource-bundle-v1",
        "bundle_id": "review_policy_test",
        "description": "review policy fixture",
        "rule_layer": {
            "enabled": True,
            "directory": "rules",
            "stable_rules_file": "stable_rules.jsonl",
            "safety_constraints_file": "safety_constraints.jsonl",
            "sop_templates_file": "sop_templates.jsonl",
            "top_k": 5,
        },
        "knowledge_layer": {
            "enabled": True,
            "directory": "knowledge",
            "evidence_file_candidates": ["evidence_chunks.jsonl"],
            "triple_file_candidates": ["triples.jsonl"],
            "top_k": 5,
            "require_triples": False,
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
    path = tmp / "bundle.yaml"
    path.write_text(yaml.safe_dump(payload, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return path


class TestReviewPolicy(unittest.TestCase):
    def test_approved_status_whitelist(self):
        self.assertEqual(
            APPROVED_STATUSES,
            frozenset({"approved", "adjudicated", "verified", "reviewed", "accepted"}),
        )
        self.assertFalse(is_unreviewed_record({"review_status": "approved"}))
        self.assertFalse(is_unreviewed_record({"review_status": "accepted"}))
        self.assertTrue(is_unreviewed_record({"review_status": "candidate"}))
        self.assertTrue(is_unreviewed_record({"review_status": "pending"}))
        self.assertTrue(is_unreviewed_record({}))
        self.assertTrue(is_unreviewed_record({"review_status": ""}))

    def test_default_bundle_manifest_not_approved_only(self):
        config = REPO_ROOT / "configs" / "resources" / "default_v1.yaml"
        bundle = load_resource_bundle(config, repo_root=REPO_ROOT)
        self.assertTrue(bundle.config.safety.allow_unreviewed_assets)
        self.assertNotEqual(bundle.manifest["review_status"], "approved_only")
        self.assertEqual(
            bundle.manifest["review_status"],
            bundle.manifest["actual_review_status"],
        )
        self.assertEqual(bundle.manifest["review_policy"], "allow_unreviewed")
        self.assertFalse(bundle.manifest["formal_resource_eligible"])
        counts = bundle.manifest["review_counts"]
        self.assertIn("candidate", counts)
        self.assertGreaterEqual(counts["candidate"] + counts["missing"], 1)
        self.assertIn("review_counts", bundle.manifest["rule_layer"])
        self.assertIn("evidence_review_counts", bundle.manifest["knowledge_layer"])
        self.assertIn("triple_review_counts", bundle.manifest["knowledge_layer"])

    def test_mixed_review_counts_and_status(self):
        with tempfile.TemporaryDirectory() as tmp_name:
            tmp = Path(tmp_name)
            config_path = _bundle_yaml(tmp, allow_unreviewed=True)
            _write_jsonl(
                tmp / "rules" / "stable_rules.jsonl",
                [
                    {
                        "rule_id": "R1",
                        "rule_statement": "approved rule",
                        "review_status": "approved",
                    },
                    {
                        "rule_id": "R2",
                        "rule_statement": "candidate rule",
                        "review_status": "candidate",
                    },
                ],
            )
            _write_jsonl(tmp / "rules" / "safety_constraints.jsonl", [])
            _write_jsonl(tmp / "rules" / "sop_templates.jsonl", [])
            _write_jsonl(
                tmp / "knowledge" / "evidence_chunks.jsonl",
                [{"chunk_id": "C1", "text": "evidence", "review_status": "verified"}],
            )
            _write_jsonl(
                tmp / "knowledge" / "triples.jsonl",
                [
                    {
                        "triple_id": "T1",
                        "head": "a",
                        "relation": "r",
                        "tail": "b",
                        "source_chunk_id": "C1",
                    }
                ],
            )
            bundle = load_resource_bundle(config_path, repo_root=tmp)
            self.assertEqual(bundle.manifest["review_status"], "mixed")
            self.assertFalse(bundle.manifest["formal_resource_eligible"])
            self.assertEqual(bundle.manifest["rule_layer"]["review_counts"]["approved"], 1)
            self.assertEqual(bundle.manifest["rule_layer"]["review_counts"]["candidate"], 1)
            self.assertEqual(
                bundle.manifest["knowledge_layer"]["evidence_review_counts"]["verified"], 1
            )
            self.assertEqual(
                bundle.manifest["knowledge_layer"]["triple_review_counts"]["missing"], 1
            )

    def test_review_status_reports_actual_status_independent_of_policy(self):
        counts = compute_review_counts(
            [{"review_status": "approved"}, {"review_status": "adjudicated"}]
        )
        self.assertEqual(actual_review_status_from_counts(counts), "approved_only")
        status = review_status_from_counts(counts, allow_unreviewed_assets=True)
        self.assertEqual(status, "approved_only")
        status_strict = review_status_from_counts(counts, allow_unreviewed_assets=False)
        self.assertEqual(status_strict, "approved_only")


if __name__ == "__main__":
    unittest.main()
