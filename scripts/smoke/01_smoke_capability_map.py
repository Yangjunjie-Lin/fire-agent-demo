from __future__ import annotations

import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _admin_smoke import dump_json, load_admin_module


def main() -> None:
    module = load_admin_module()
    capability_map = module.build_capability_map()
    dump_json(
        {
            "stage": "smoke_capability_map_v1",
            "capability_order": capability_map.get("capability_order"),
            "capability_map_summary": module.build_capability_map_summary(capability_map),
            "research_demo_only": True,
            "real_world_execution_allowed": False,
            "allow_llm": False,
            "allow_persist": False,
            "automatic_ingestion_performed": False,
            "processed_assets_modified": False,
        }
    )


if __name__ == "__main__":
    main()

