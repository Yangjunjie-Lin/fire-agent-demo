"""Shared output contracts used by Composer and Final Gate."""

from fire_agent_demo.runtime.stages.output.contracts.authority_projection import (
    build_hitl_release_receipt,
    project_authority,
)
from fire_agent_demo.runtime.stages.output.contracts.content_models import (
    CONTENT_UNIT_SCHEMA_VERSION,
    ClaimType,
    ReleaseRequirement,
    VisibilityClass,
)
from fire_agent_demo.runtime.stages.output.contracts.schema_validation import (
    validate_m3_artifact,
    validate_output_artifact,
)

__all__ = [
    "CONTENT_UNIT_SCHEMA_VERSION",
    "ClaimType",
    "ReleaseRequirement",
    "VisibilityClass",
    "build_hitl_release_receipt",
    "project_authority",
    "validate_m3_artifact",
    "validate_output_artifact",
]
