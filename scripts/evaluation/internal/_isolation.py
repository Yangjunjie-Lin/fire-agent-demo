"""Import / credential isolation helpers for the internal evaluation plane."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[3]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import os
import sys
from typing import Mapping


FORBIDDEN_MODULES = (
    "deepeval",
    "scripts.evaluation.external",
    "scripts.evaluation.external.deepeval",
)
FORBIDDEN_ENV_PREFIXES = ("DEEPEVAL_JUDGE_",)
CROSS_CREDENTIAL_KEYS = ("DEEPEVAL_JUDGE_API_KEY",)


def refuse_forbidden_imports() -> None:
    for name in FORBIDDEN_MODULES:
        if name in sys.modules or any(
            loaded == name or loaded.startswith(f"{name}.") for loaded in sys.modules
        ):
            raise RuntimeError(
                f"internal_evaluation_isolation_violation: module already loaded: {name}"
            )


def refuse_deepeval_credentials(
    environment: Mapping[str, str] | None = None,
    *,
    live: bool = False,
) -> None:
    env = os.environ if environment is None else environment
    if not live:
        return
    for key in CROSS_CREDENTIAL_KEYS:
        if str(env.get(key) or "").strip():
            raise RuntimeError(
                f"cross_credential: {key} must not be set for internal live commands"
            )
    for key, value in env.items():
        if key.startswith(FORBIDDEN_ENV_PREFIXES) and str(value or "").strip():
            raise RuntimeError(
                f"cross_credential: {key} must not be set for internal live commands"
            )


__all__ = [
    "FORBIDDEN_ENV_PREFIXES",
    "FORBIDDEN_MODULES",
    "refuse_deepeval_credentials",
    "refuse_forbidden_imports",
]
