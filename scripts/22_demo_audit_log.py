from __future__ import annotations

import runpy
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parent / "demo" / "22_demo_audit_log.py"

runpy.run_path(str(SCRIPT_PATH), run_name="__main__")