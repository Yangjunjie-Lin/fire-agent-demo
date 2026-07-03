from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _admin_smoke import add_demo_app_args, create_demo_app, dump_json, load_admin_module


def main() -> None:
    parser = argparse.ArgumentParser(description="Offline knowledge dry-run to Data Browser link check.")
    add_demo_app_args(parser)
    args = parser.parse_args()

    module = load_admin_module()
    offline_summary = module.build_offline_knowledge_dry_run(module.REPO_ROOT)
    app = create_demo_app(
        operator=args.operator,
        admin_password=args.admin_password,
        write_runtime_records=args.runtime_write,
    )
    result = app.data_browser_summary(offline_dry_run_summary=offline_summary)
    dump_json(
        {
            "stage": "integration_offline_to_data_browser_v1",
            "data_browser_result": {
                "capability_id": result.get("capability_id"),
                "status": result.get("status"),
                "mode": result.get("mode"),
                "writes_processed_assets": result.get("writes_processed_assets"),
                "runtime_records_written": result.get("runtime_records_written"),
            },
            "offline_knowledge_flow_link": (result.get("summary") or {})
            .get("cross_module_links", {})
            .get("offline_knowledge_flow"),
        }
    )


if __name__ == "__main__":
    main()

