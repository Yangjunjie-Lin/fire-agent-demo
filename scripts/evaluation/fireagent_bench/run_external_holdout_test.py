#!/usr/bin/env python3
"""Deprecated wrapper: use run_legacy_internal_aggregate.py.

The former external_holdout name is incorrect: this evaluates an internal
aggregate of existing splits, not external generalization.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

_TARGET = Path(__file__).resolve().with_name("run_legacy_internal_aggregate.py")


def main() -> None:
    print(
        "DEPRECATED: run_external_holdout_test.py has been renamed to "
        "run_legacy_internal_aggregate.py. The former 'external_holdout' name "
        "must not be claimed as external generalization. Forwarding...",
        file=sys.stderr,
    )
    sys.argv[0] = str(_TARGET)
    runpy.run_path(str(_TARGET), run_name="__main__")


if __name__ == "__main__":
    main()
