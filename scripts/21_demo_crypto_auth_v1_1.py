from __future__ import annotations

import runpy
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parent / "demo" / "21_demo_crypto_auth_v1_1.py"

runpy.run_path(str(SCRIPT_PATH), run_name="__main__")