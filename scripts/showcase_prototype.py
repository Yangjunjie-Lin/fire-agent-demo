from __future__ import annotations

# Top-level research prototype showcase entrypoint.
# Preferred entrypoint:
# python scripts/showcase_prototype.py --run full

import runpy
from pathlib import Path


if __name__ == "__main__":
    target = (
        Path(__file__).resolve().parent
        / "demo"
        / "39_demo_prototype_control_panel.py"
    )
    runpy.run_path(str(target), run_name="__main__")
