from __future__ import annotations

import runpy
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parent / "demo" / "23_demo_secure_full_pipeline.py"

runpy.run_path(str(SCRIPT_PATH), run_name="__main__")