"""Top-level showcase entrypoint for the research prototype."""

from __future__ import annotations

import runpy
from pathlib import Path


if __name__ == "__main__":
    scripts_dir = Path(__file__).resolve().parent
    target = scripts_dir / "demo" / "prototype_control_panel.py"

    if not target.exists():
        target = scripts_dir / "demo" / "39_demo_prototype_control_panel.py"

    runpy.run_path(str(target), run_name="__main__")
