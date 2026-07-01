"""Top-level showcase entrypoint for the secure pipeline walkthrough."""

from __future__ import annotations

import runpy
import sys
from pathlib import Path


SCRIPT_PATH = Path(__file__).resolve().parent / "demo" / "23_demo_secure_full_pipeline.py"


def main() -> None:
    sys.argv = [
        str(SCRIPT_PATH),
        "--approve-all",
        "--use-demo-keys",
        "--init-demo-keys",
    ]

    runpy.run_path(str(SCRIPT_PATH), run_name="__main__")


if __name__ == "__main__":
    main()
