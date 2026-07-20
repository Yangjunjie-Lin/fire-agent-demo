"""Deprecated wrapper; use generate_test_consolidation_manifest.py."""

from __future__ import annotations

import runpy
import warnings
from pathlib import Path

warnings.warn(
    "generate_test_migration_manifest.py is deprecated; use generate_test_consolidation_manifest.py",
    DeprecationWarning,
    stacklevel=2,
)
runpy.run_path(str(Path(__file__).with_name("generate_test_consolidation_manifest.py")), run_name="__main__")
