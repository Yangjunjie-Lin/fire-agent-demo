"""Import / credential isolation helpers for the external DeepEval plane."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[4]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import os
import sys
from typing import Mapping


FORBIDDEN_MODULES = (
    "fire_agent_demo.control_planes.scenario_runner",
    "fire_agent_demo.runtime.pipeline",
    "fire_agent_demo.scenario_runner",
)
FORBIDDEN_RUNTIME_PREFIXES = (
    "fire_agent_demo.runtime.stages",
)
AGENT_CREDENTIAL_KEYS = ("LLM_API_KEY",)
PIPELINE_CALL_NAMES = (
    "run_scenario",
    "run_pipeline",
    "execute_pipeline",
)


def refuse_forbidden_imports() -> None:
    for name in FORBIDDEN_MODULES:
        if name in sys.modules or any(
            loaded == name or loaded.startswith(f"{name}.") for loaded in sys.modules
        ):
            raise RuntimeError(
                f"external_deepeval_isolation_violation: module already loaded: {name}"
            )
    for prefix in FORBIDDEN_RUNTIME_PREFIXES:
        if any(
            loaded == prefix or loaded.startswith(f"{prefix}.") for loaded in sys.modules
        ):
            raise RuntimeError(
                f"external_deepeval_isolation_violation: runtime stage loaded: {prefix}"
            )


def refuse_agent_credentials(
    environment: Mapping[str, str] | None = None,
    *,
    live: bool = False,
) -> None:
    env = os.environ if environment is None else environment
    if not live:
        return
    for key in AGENT_CREDENTIAL_KEYS:
        if str(env.get(key) or "").strip():
            raise RuntimeError(
                f"cross_credential: {key} must not be set for external live probe/evaluate"
            )


def resolve_judge_model(
    configured: str | None,
    environment: Mapping[str, str] | None = None,
    *,
    allow_mock_placeholder: bool = False,
) -> str:
    env = os.environ if environment is None else environment
    text = str(configured or "").strip()
    needs_env = (not text) or ("${" in text) or (text == "live-judge-model-placeholder")
    if needs_env:
        resolved = str(env.get("DEEPEVAL_JUDGE_MODEL") or "").strip()
        if resolved:
            return resolved
        if allow_mock_placeholder:
            return "mock-judge-model"
        raise SystemExit(2)  # judge_model_unresolved
    return text


__all__ = [
    "AGENT_CREDENTIAL_KEYS",
    "FORBIDDEN_MODULES",
    "FORBIDDEN_RUNTIME_PREFIXES",
    "PIPELINE_CALL_NAMES",
    "refuse_agent_credentials",
    "refuse_forbidden_imports",
    "resolve_judge_model",
]
