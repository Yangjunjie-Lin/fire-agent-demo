"""Deprecated wrapper; use check_canonical_architecture.py."""

from __future__ import annotations

import runpy
import warnings
from pathlib import Path

warnings.warn(
    "check_architecture_convergence.py is deprecated; use check_canonical_architecture.py",
    DeprecationWarning,
    stacklevel=2,
)
runpy.run_path(str(Path(__file__).with_name("check_canonical_architecture.py")), run_name="__main__")
