"""Ablation effective manifest tests."""

from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.resource_experiments.runner import (
    AblationFingerprint,
    build_effective_resource_manifest,
    compute_effective_resource_fingerprint,
    sha256_text,
    stable_json_dumps,
)


def _parent_manifest() -> dict:
    return {
        "schema_version": "fireagent-resource-manifest-v1",
        "bundle_id": "fireagent_resources_default_v1",
        "bundle_config_sha256": "a" * 64,
        "resource_bundle_sha256": "b" * 64,
        "actual_review_status": "approved_only",
        "review_policy": "approved_only",
        "review_status": "approved_only",
        "formal_resource_eligible": True,
        "review_counts": {
            "approved": 10,
            "adjudicated": 0,
            "verified": 0,
            "reviewed": 0,
            "candidate": 0,
            "missing": 0,
            "other": 0,
        },
        "rule_layer": {"record_count": 10, "corpus_sha256": "c" * 64},
        "knowledge_layer": {
            "evidence_chunk_count": 20,
            "triple_count": 5,
            "corpus_sha256": "d" * 64,
        },
        "dynamic_layer": {"default_backend": "none"},
        "real_world_execution_allowed": False,
    }


def test_no_ablation_preserves_parent_fields():
    parent = _parent_manifest()
    ablation = AblationFingerprint(
        parent_resource_bundle_id=None,
        parent_resource_bundle_sha256=None,
        effective_resource_bundle_id=parent["bundle_id"],
        effective_resource_bundle_sha256=parent["resource_bundle_sha256"],
        effective_rule_count=10,
        effective_evidence_chunk_count=20,
        effective_triple_count=5,
        suppress_dynamic_snapshots=False,
        resource_ablation_id=None,
        disabled_resources=(),
        is_ablation=False,
    )
    effective = build_effective_resource_manifest(
        parent_manifest=parent, ablation=ablation
    )
    assert effective["bundle_config_sha256"] == parent["bundle_config_sha256"]
    assert effective["resource_formal_eligible"] is True


def test_ablation_includes_bundle_config_sha256_and_parent_identity():
    parent = _parent_manifest()
    ablation = AblationFingerprint(
        parent_resource_bundle_id=parent["bundle_id"],
        parent_resource_bundle_sha256=parent["resource_bundle_sha256"],
        effective_resource_bundle_id=f"{parent['bundle_id']}::resource_no_4a",
        effective_resource_bundle_sha256="e" * 64,
        effective_rule_count=0,
        effective_evidence_chunk_count=20,
        effective_triple_count=5,
        suppress_dynamic_snapshots=False,
        resource_ablation_id="resource_no_4a",
        disabled_resources=("rules",),
        is_ablation=True,
    )
    effective = build_effective_resource_manifest(
        parent_manifest=parent, ablation=ablation
    )
    assert effective["bundle_config_sha256"] == parent["bundle_config_sha256"]
    assert effective["parent_resource_bundle_sha256"] == parent["resource_bundle_sha256"]
    assert effective["effective_resource_bundle_sha256"] == "e" * 64
    assert effective["resource_formal_eligible"] is True
    assert effective["formal_ineligibility_reasons"] == []


def test_different_ablation_sets_have_different_effective_sha():
    parent_sha = "b" * 64
    parent_config_sha = "a" * 64
    base = {
        "parent_resource_bundle_sha256": parent_sha,
        "parent_bundle_config_sha256": parent_config_sha,
        "resource_ablation_id": "x",
        "disabled_resources": ["rules"],
        "rule_ids": ["R1"],
        "evidence_ids": ["E1"],
        "triple_ids": ["T1"],
        "suppress_dynamic_snapshots": False,
    }
    sha_a = sha256_text(stable_json_dumps(base))
    sha_b = sha256_text(
        stable_json_dumps({**base, "rule_ids": ["R2"], "resource_ablation_id": "y"})
    )
    assert sha_a != sha_b


def test_unapproved_parent_ablation_not_formal_eligible():
    parent = _parent_manifest()
    parent["formal_resource_eligible"] = False
    parent["actual_review_status"] = "mixed"
    ablation = AblationFingerprint(
        parent_resource_bundle_id=parent["bundle_id"],
        parent_resource_bundle_sha256=parent["resource_bundle_sha256"],
        effective_resource_bundle_id=f"{parent['bundle_id']}::resource_no_4a",
        effective_resource_bundle_sha256="e" * 64,
        effective_rule_count=0,
        effective_evidence_chunk_count=20,
        effective_triple_count=5,
        suppress_dynamic_snapshots=False,
        resource_ablation_id="resource_no_4a",
        disabled_resources=("rules",),
        is_ablation=True,
    )
    effective = build_effective_resource_manifest(
        parent_manifest=parent, ablation=ablation
    )
    assert effective["resource_formal_eligible"] is False
    assert effective["formal_ineligibility_reasons"]
