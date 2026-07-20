"""Deprecated wrapper; use generate_architecture_inventory.py."""

from __future__ import annotations

import runpy
import warnings
from pathlib import Path

warnings.warn(
    "generate_m4_inventory.py is deprecated; use generate_architecture_inventory.py",
    DeprecationWarning,
    stacklevel=2,
)
runpy.run_path(str(Path(__file__).with_name("generate_architecture_inventory.py")), run_name="__main__")
