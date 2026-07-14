#!/usr/bin/env python3
"""Lightweight documentation hygiene check for repository maintenance."""

from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

# Reuse the pytest contract as a CLI.
from tests.test_documentation_links import (  # noqa: E402
    test_active_docs_avoid_forbidden_legacy_paths,
    test_architecture_source_exists,
    test_canonical_scripts_exist,
    test_no_external_holdout_mislabel_in_active_guides,
    test_readmes_state_no_finetuning,
)


def main() -> int:
    checks = [
        test_canonical_scripts_exist,
        test_architecture_source_exists,
        test_readmes_state_no_finetuning,
        test_active_docs_avoid_forbidden_legacy_paths,
        test_no_external_holdout_mislabel_in_active_guides,
    ]
    for check in checks:
        check()
        print(f"ok: {check.__name__}")
    print("documentation checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
