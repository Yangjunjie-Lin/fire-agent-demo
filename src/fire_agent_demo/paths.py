"""Deprecated façade for :mod:`fire_agent_demo.shared.paths`."""

from fire_agent_demo.compatibility import warn_deprecated_import
from fire_agent_demo.shared.paths import (
    BENCHMARK_ROOT,
    CONFIG_ROOT,
    DATA_DIR,
    OUTPUT_ROOT,
    PACKAGE_ROOT,
    PROCESSED_DATA_DIR,
    PROJECT_ROOT,
    REPO_ROOT,
    SCHEMA_ROOT,
    SRC_ROOT,
)

warn_deprecated_import("fire_agent_demo.paths", "fire_agent_demo.shared.paths")

__all__ = [
    "BENCHMARK_ROOT",
    "CONFIG_ROOT",
    "DATA_DIR",
    "OUTPUT_ROOT",
    "PACKAGE_ROOT",
    "PROCESSED_DATA_DIR",
    "PROJECT_ROOT",
    "REPO_ROOT",
    "SCHEMA_ROOT",
    "SRC_ROOT",
]
