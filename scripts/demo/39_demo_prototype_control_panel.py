# Deprecated compatibility wrapper.
# Preferred internal entrypoint:
# python scripts/demo/prototype_control_panel.py
# Preferred top-level showcase:
# python scripts/showcase_prototype.py

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    target = Path(__file__).resolve().parent / "prototype_control_panel.py"
    runpy.run_path(str(target), run_name="__main__")
