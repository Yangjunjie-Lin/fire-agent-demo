"""Canonical cross-platform repository paths.

This is the only production module that derives the repository root from its
own location.  Runtime stages and control planes consume the exported paths.
"""

from __future__ import annotations

from pathlib import Path


PACKAGE_ROOT = Path(__file__).resolve().parents[1]
SRC_ROOT = PACKAGE_ROOT.parent
REPO_ROOT = SRC_ROOT.parent
PROJECT_ROOT = REPO_ROOT
CONFIG_ROOT = REPO_ROOT / "configs"
SCHEMA_ROOT = REPO_ROOT / "schemas"
BENCHMARK_ROOT = REPO_ROOT / "benchmarks"
OUTPUT_ROOT = REPO_ROOT / "outputs"
DATA_DIR = REPO_ROOT / "data"
PROCESSED_DATA_DIR = DATA_DIR / "processed"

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

