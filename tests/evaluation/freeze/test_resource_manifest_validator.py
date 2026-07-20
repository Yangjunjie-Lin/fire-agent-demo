"""Resource manifest validator tests."""

from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.freeze.resource_manifest_validator import (
    validate_resource_manifest,
)


def _valid_manifest(**overrides):
    payload = {
        "schema_version": "fireagent-resource-manifest-v1",
        "bundle_id": "bundle",
        "resource_bundle_sha256": "a" * 64,
        "bundle_config_sha256": "b" * 64,
        "actual_review_status": "approved_only",
        "formal_resource_eligible": True,
        "review_counts": {
            "approved": 1,
            "candidate": 0,
            "missing": 0,
            "other": 0,
        },
        "real_world_execution_allowed": False,
    }
    payload.update(overrides)
    return payload


def test_ablation_manifest_requires_parent_and_effective_identity():
    manifest = _valid_manifest(
        resource_ablation_id="resource_no_4a",
        parent_resource_bundle_id="parent",
        parent_resource_bundle_sha256="c" * 64,
        effective_resource_bundle_id="parent::resource_no_4a",
        effective_resource_bundle_sha256="d" * 64,
    )
    result = validate_resource_manifest(manifest)
    assert result["resource_manifest_validation_passed"] is True


def test_missing_bundle_config_sha256_fails():
    manifest = _valid_manifest()
    del manifest["bundle_config_sha256"]
    result = validate_resource_manifest(manifest)
    assert result["resource_manifest_validation_passed"] is False
    assert any("bundle_config_sha256" in err for err in result["errors"])


def test_formal_eligible_rejects_candidate_counts():
    manifest = _valid_manifest(
        review_counts={
            "approved": 1,
            "candidate": 1,
            "missing": 0,
            "other": 0,
        }
    )
    result = validate_resource_manifest(manifest)
    assert result["resource_manifest_validation_passed"] is False
