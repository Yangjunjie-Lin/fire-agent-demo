from __future__ import annotations

import argparse
import sys
from pathlib import Path


SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from _admin_smoke import add_demo_app_args, create_demo_app, dump_json


def main() -> None:
    parser = argparse.ArgumentParser(description="Safe admin full-system walkthrough wrapper.")
    add_demo_app_args(parser)
    args = parser.parse_args()

    app = create_demo_app(
        operator=args.operator,
        admin_password=args.admin_password,
        write_runtime_records=args.runtime_write,
    )
    dump_json(
        app.full_system_walkthrough(
            scenario_text=args.scenario,
            review_choice=args.review,
            save_incident_record=False,
        )
    )


if __name__ == "__main__":
    main()

