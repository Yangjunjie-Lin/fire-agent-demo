"""Helpers for legacy script entrypoints."""

from __future__ import annotations

import runpy
from pathlib import Path


def run_script(relative_path: str) -> None:
    script_path = Path(__file__).resolve().parent / relative_path
    runpy.run_path(str(script_path), run_name="__main__")

