"""Resolve and remap evaluation output/artifact roots for staging runs.

When ``FIREAGENT_OUTPUT_ROOT`` / ``FIREAGENT_ARTIFACT_ROOT`` (or matching CLI
flags) are set, paths under the repo's formal ``outputs/`` or ``artifacts/``
trees are rewritten under the staging roots so generators never overwrite
formal directories.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path
from typing import Literal

Kind = Literal["output", "artifact"]

ENV_OUTPUT_ROOT = "FIREAGENT_OUTPUT_ROOT"
ENV_ARTIFACT_ROOT = "FIREAGENT_ARTIFACT_ROOT"


def resolve_output_root(cli_value: Path | str | None = None) -> Path | None:
    """Return the output root from CLI, else ``FIREAGENT_OUTPUT_ROOT``, else None."""
    if cli_value is not None and str(cli_value).strip():
        return Path(cli_value).expanduser().resolve()
    env = os.environ.get(ENV_OUTPUT_ROOT)
    if env and env.strip():
        return Path(env).expanduser().resolve()
    return None


def resolve_artifact_root(cli_value: Path | str | None = None) -> Path | None:
    """Return the artifact root from CLI, else ``FIREAGENT_ARTIFACT_ROOT``, else None."""
    if cli_value is not None and str(cli_value).strip():
        return Path(cli_value).expanduser().resolve()
    env = os.environ.get(ENV_ARTIFACT_ROOT)
    if env and env.strip():
        return Path(env).expanduser().resolve()
    return None


def remap_under_root(
    path: Path,
    *,
    kind: Kind,
    output_root: Path | None,
    artifact_root: Path | None,
    repo_root: Path,
) -> Path:
    """Rewrite ``path`` under a staging root when it lives under formal trees.

    - If ``kind=="output"`` and ``output_root`` is set, paths under
      ``repo_root/outputs`` become ``output_root / relative``.
    - If ``kind=="artifact"`` and ``artifact_root`` is set, paths under
      ``repo_root/artifacts`` become ``artifact_root / relative``.
    - Paths already under the active staging root are left unchanged.
    - When the corresponding root is unset, ``path`` is returned unchanged.
    """
    root = output_root if kind == "output" else artifact_root
    if root is None:
        return path

    formal_name = "outputs" if kind == "output" else "artifacts"
    formal_root = (Path(repo_root) / formal_name).resolve()
    staging_root = Path(root).resolve()
    path_res = Path(path).expanduser().resolve()

    try:
        path_res.relative_to(staging_root)
        return path_res
    except ValueError:
        pass

    try:
        relative = path_res.relative_to(formal_root)
    except ValueError:
        return path

    return staging_root / relative


def remap_generated_path(
    path: Path,
    *,
    output_root: Path | None,
    artifact_root: Path | None,
    repo_root: Path,
) -> Path:
    """Remap a path under formal ``outputs/`` or ``artifacts/`` as appropriate."""
    remapped = remap_under_root(
        path,
        kind="output",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=repo_root,
    )
    return remap_under_root(
        remapped,
        kind="artifact",
        output_root=output_root,
        artifact_root=artifact_root,
        repo_root=repo_root,
    )


def add_path_root_arguments(parser: argparse.ArgumentParser) -> None:
    """Attach optional ``--output-root`` / ``--artifact-root`` flags."""
    parser.add_argument(
        "--output-root",
        type=Path,
        default=None,
        help=(
            "Rewrite writes under repo outputs/ into this directory. "
            f"Overrides ${ENV_OUTPUT_ROOT} when set."
        ),
    )
    parser.add_argument(
        "--artifact-root",
        type=Path,
        default=None,
        help=(
            "Rewrite writes under repo artifacts/ into this directory. "
            f"Overrides ${ENV_ARTIFACT_ROOT} when set."
        ),
    )
