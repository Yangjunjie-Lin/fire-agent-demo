"""Deprecated wrapper; use compare_architecture_behavior.py."""

from __future__ import annotations

import runpy
import warnings
from pathlib import Path

warnings.warn(
    "compare_m4_behavior.py is deprecated; use compare_architecture_behavior.py",
    DeprecationWarning,
    stacklevel=2,
)
runpy.run_path(str(Path(__file__).with_name("compare_architecture_behavior.py")), run_name="__main__")
