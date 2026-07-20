"""Freeze-time validators and orchestration for paper artifact reproduction."""

from __future__ import annotations

from fire_agent_demo.control_planes.evaluation.freeze.checksum_validator import (
    sha256_file,
    validate_checksum_references,
    validate_checksums,
    validate_manifest_checksums,
    validate_registry_checksums,
)
from fire_agent_demo.control_planes.evaluation.freeze.commit_validator import (
    assert_same_source_commit,
    validate_head_consistency,
)
from fire_agent_demo.control_planes.evaluation.freeze.deterministic_validator import (
    NORMALIZED_JSON_KEYS,
    canonical_file_digest,
    compare_deterministic_trees,
    normalize_for_compare,
)
from fire_agent_demo.control_planes.evaluation.freeze.experiment_manifest_validator import (
    validate_experiment_manifest,
    validate_experiment_manifest_path,
)
from fire_agent_demo.control_planes.evaluation.freeze.leakage_validator import (
    EXTENDED_FORBIDDEN_KEYS,
    FORBIDDEN_KEYS,
    scan_runner_input_cases,
    validate_runner_leakage,
)
from fire_agent_demo.control_planes.evaluation.freeze.manifest_builder import (
    build_manifest,
    write_summary_from_registry,
)
from fire_agent_demo.control_planes.evaluation.freeze.mock_formal_validator import (
    scan_formal_tree,
    validate_mock_formal_isolation,
)
from fire_agent_demo.control_planes.evaluation.freeze.orchestration import FreezeOptions, run_freeze
from fire_agent_demo.control_planes.evaluation.freeze.path_context import FreezePathContext
from fire_agent_demo.control_planes.evaluation.freeze.performance_integrity_validator import (
    validate_performance_integrity,
    validate_performance_integrity_path,
)
from fire_agent_demo.control_planes.evaluation.freeze.plan import (
    ALLOWED_GENERATED_PATH_PREFIXES,
    DETERMINISTIC_COMPARE_PATHS,
    FORBIDDEN_SOURCE_PREFIXES,
    build_pipeline_steps,
)
from fire_agent_demo.control_planes.evaluation.freeze.resource_manifest_validator import (
    validate_resource_manifest,
    validate_resource_manifest_path,
)
from fire_agent_demo.control_planes.evaluation.freeze.runtime_config_validator import (
    validate_runtime_config_artifacts,
)
from fire_agent_demo.control_planes.evaluation.freeze.preflight import (
    behind_main_count,
    changed_paths,
    git_porcelain,
    git_sha,
    load_yaml_or_json,
    run_preflight,
    unexpected_changes,
)
from fire_agent_demo.control_planes.evaluation.freeze.publish_validator import (
    PublishMapping,
    default_publish_map,
    load_publish_map,
    transactional_publish,
    transactional_publish_batch,
    transactional_publish_one,
    write_publish_status,
)
from fire_agent_demo.control_planes.evaluation.freeze.publisher import atomic_publish
from fire_agent_demo.control_planes.evaluation.freeze.report_sync_validator import (
    compare_metric_dicts,
    extract_metrics_from_evaluation,
    extract_metrics_from_registry_entry,
    parse_markdown_metric_tables,
    validate_report_sync,
    validate_report_sync_paths,
)
from fire_agent_demo.control_planes.evaluation.freeze.required_validators import (
    CORE_VALIDATOR_KEYS,
    RESOURCE_EXPERIMENT_VALIDATOR_KEYS,
    core_validators_ok,
    required_validator_passed,
    resource_validators_ok,
)
from fire_agent_demo.control_planes.evaluation.freeze.staging import (
    awaiting_formal_payload,
    run_pipeline,
    staging_env,
    write_json,
)
from fire_agent_demo.control_planes.evaluation.freeze.validator_runner import (
    flag_from_validator,
    run_validators,
)

__all__ = [
    "ALLOWED_GENERATED_PATH_PREFIXES",
    "CORE_VALIDATOR_KEYS",
    "DETERMINISTIC_COMPARE_PATHS",
    "EXTENDED_FORBIDDEN_KEYS",
    "FORBIDDEN_KEYS",
    "FORBIDDEN_SOURCE_PREFIXES",
    "FreezeOptions",
    "FreezePathContext",
    "NORMALIZED_JSON_KEYS",
    "RESOURCE_EXPERIMENT_VALIDATOR_KEYS",
    "assert_same_source_commit",
    "atomic_publish",
    "awaiting_formal_payload",
    "behind_main_count",
    "build_manifest",
    "build_pipeline_steps",
    "canonical_file_digest",
    "changed_paths",
    "compare_deterministic_trees",
    "compare_metric_dicts",
    "core_validators_ok",
    "default_publish_map",
    "extract_metrics_from_evaluation",
    "extract_metrics_from_registry_entry",
    "flag_from_validator",
    "git_porcelain",
    "git_sha",
    "load_publish_map",
    "load_yaml_or_json",
    "normalize_for_compare",
    "parse_markdown_metric_tables",
    "PublishMapping",
    "required_validator_passed",
    "resource_validators_ok",
    "run_freeze",
    "run_pipeline",
    "run_preflight",
    "run_validators",
    "scan_formal_tree",
    "scan_runner_input_cases",
    "sha256_file",
    "staging_env",
    "transactional_publish",
    "transactional_publish_batch",
    "transactional_publish_one",
    "unexpected_changes",
    "validate_checksum_references",
    "validate_checksums",
    "validate_experiment_manifest",
    "validate_experiment_manifest_path",
    "validate_head_consistency",
    "validate_manifest_checksums",
    "validate_mock_formal_isolation",
    "validate_performance_integrity",
    "validate_performance_integrity_path",
    "validate_registry_checksums",
    "validate_report_sync",
    "validate_report_sync_paths",
    "validate_resource_manifest",
    "validate_resource_manifest_path",
    "validate_runner_leakage",
    "validate_runtime_config_artifacts",
    "write_json",
    "write_publish_status",
    "write_summary_from_registry",
]
