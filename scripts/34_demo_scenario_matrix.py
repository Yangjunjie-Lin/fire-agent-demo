from __future__ import annotations

import runpy
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
SCRIPT_PATH = REPO_ROOT / "scripts" / "demo" / "34_demo_scenario_matrix.py"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


if __name__ == "__main__":
    runpy.run_path(str(SCRIPT_PATH), run_name="__main__")
else:
    _demo_globals = runpy.run_path(str(SCRIPT_PATH))
    for _name, _value in _demo_globals.items():
        if not _name.startswith("__"):
            globals()[_name] = _value
