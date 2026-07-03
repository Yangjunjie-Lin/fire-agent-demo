from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _admin_smoke import add_demo_app_args, create_demo_app, dump_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Online incident flow to evaluation preview link check.")
    add_demo_app_args(parser)
    args = parser.parse_args()

    app = create_demo_app(
        operator=args.operator,
        admin_password=args.admin_password,
        write_runtime_records=args.runtime_write,
    )
    app.new_incident(args.scenario)
    app.run_integrated()
    result = app.evaluation_preview()
    dump_json(
        {
            "stage": "integration_online_to_evaluation_v1",
            "evaluation_result": {
                "capability_id": result.get("capability_id"),
                "status": result.get("status"),
                "mode": result.get("mode"),
                "writes_processed_assets": result.get("writes_processed_assets"),
                "runtime_records_written": result.get("runtime_records_written"),
            },
            "online_incident_flow_link": (result.get("summary") or {})
            .get("cross_module_links", {})
            .get("online_incident_flow"),
        }
    )


if __name__ == "__main__":
    main()

