from __future__ import annotations

import json
from typing import Any


def render(value: Any, *, output_format: str = "text") -> None:
    if output_format == "json":
        print(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True, default=str))
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, (dict, list, tuple)):
                print(f"{key}: {json.dumps(item, ensure_ascii=False, sort_keys=True, default=str)}")
            else: print(f"{key}: {item}")
    elif isinstance(value, list):
        for item in value: print(json.dumps(item, ensure_ascii=False, sort_keys=True, default=str))
    else: print(value)
