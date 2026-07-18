from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
if str(SRC) not in sys.path: sys.path.insert(0, str(SRC))


def run(command: str) -> int:
    from fire_agent_demo.control_planes.resource_admin.cli.commands import main
    args = list(sys.argv[1:]); prefix: list[str] = []
    if "--config" in args:
        index = args.index("--config")
        if index + 1 >= len(args): raise SystemExit("--config requires a path")
        prefix = args[index:index + 2]; del args[index:index + 2]
    return main([*prefix, command, *args])
