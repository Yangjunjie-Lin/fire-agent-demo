"""Subprocess helpers that keep internal plane free of DeepEval imports."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[3]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import json
import os
from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from typing import Any, Mapping, Sequence

from scripts.evaluation.internal._bootstrap import REPO_ROOT


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def python_env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    src = str(REPO_ROOT / "src")
    current = env.get("PYTHONPATH")
    env["PYTHONPATH"] = os.pathsep.join((str(REPO_ROOT), src, current)) if current else os.pathsep.join(
        (str(REPO_ROOT), src)
    )
    if extra:
        env.update({str(key): str(value) for key, value in extra.items()})
    return env


def run_python_script(
    script: str | Path,
    args: Sequence[str] | None = None,
    *,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
) -> int:
    command = [sys.executable, str(script), *(args or ())]
    completed = subprocess.run(
        command,
        cwd=str(cwd or REPO_ROOT),
        env=dict(env) if env is not None else python_env(),
        check=False,
    )
    return int(completed.returncode)


def record_manifest(
    output_dir: Path,
    *,
    command: str,
    exit_code: int,
    details: Mapping[str, Any] | None = None,
) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / "manifest.json"
    payload = {
        "schema_version": "internal-evaluation-stage-manifest-v1",
        "plane": "internal_system_evaluation",
        "command": command,
        "exit_code": exit_code,
        "created_at": utc_now(),
        "details": dict(details or {}),
    }
    write_json(path, payload)
    return path


__all__ = ["python_env", "record_manifest", "run_python_script", "utc_now", "write_json"]
