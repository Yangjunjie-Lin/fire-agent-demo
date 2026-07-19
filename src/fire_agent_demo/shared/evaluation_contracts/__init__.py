"""Shared evaluation artifact contracts (schema, hashes, read-only validation).

This package must stay free of deepeval, runtime stage, pipeline, judge, and
metric imports. It is the only allowed cross-system bridge surface for
FrozenPredictionBundle artifacts.
"""

from fire_agent_demo.shared.evaluation_contracts.frozen_prediction_bundle import (
    PRODUCER_SUITE_INTERNAL,
    SCHEMA_PATH,
    SCHEMA_VERSION,
    FrozenPredictionBundle,
    FrozenPredictionRecord,
    evaluate_reproducibility_completeness,
    load_bundle,
    load_schema,
    serialize_bundle,
    validate_bundle,
    verify_file_sha256,
    write_bundle,
)
from fire_agent_demo.shared.evaluation_contracts.hashes import (
    sha256_bytes,
    sha256_file,
    sha256_json,
)

__all__ = [
    "PRODUCER_SUITE_INTERNAL",
    "SCHEMA_PATH",
    "SCHEMA_VERSION",
    "FrozenPredictionBundle",
    "FrozenPredictionRecord",
    "load_bundle",
    "load_schema",
    "serialize_bundle",
    "sha256_bytes",
    "sha256_file",
    "sha256_json",
    "validate_bundle",
    "verify_file_sha256",
    "write_bundle",
    "evaluate_reproducibility_completeness",
]
