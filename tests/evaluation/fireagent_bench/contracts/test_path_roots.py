"""Unit tests for output/artifact path root remapping."""

from __future__ import annotations

from pathlib import Path

import pytest

from fire_agent_demo.control_planes.evaluation.freeze.path_roots import (
    remap_under_root,
    resolve_artifact_root,
    resolve_output_root,
)


def test_resolve_roots_prefer_cli_over_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    cli_out = tmp_path / "cli_outputs"
    cli_art = tmp_path / "cli_artifacts"
    env_out = tmp_path / "env_outputs"
    env_art = tmp_path / "env_artifacts"
    monkeypatch.setenv("FIREAGENT_OUTPUT_ROOT", str(env_out))
    monkeypatch.setenv("FIREAGENT_ARTIFACT_ROOT", str(env_art))

    assert resolve_output_root(cli_out) == cli_out.resolve()
    assert resolve_artifact_root(cli_art) == cli_art.resolve()
    assert resolve_output_root(None) == env_out.resolve()
    assert resolve_artifact_root(None) == env_art.resolve()


def test_resolve_roots_unset(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.delenv("FIREAGENT_OUTPUT_ROOT", raising=False)
    monkeypatch.delenv("FIREAGENT_ARTIFACT_ROOT", raising=False)
    assert resolve_output_root(None) is None
    assert resolve_artifact_root(None) is None
    assert resolve_output_root("") is None
    assert resolve_artifact_root("   ") is None


def test_remap_under_root_rewrites_formal_outputs(tmp_path: Path):
    repo = tmp_path / "repo"
    formal = repo / "outputs" / "fireagent_bench_v1" / "seed_curated" / "eval.json"
    formal.parent.mkdir(parents=True)
    formal.write_text("{}", encoding="utf-8")
    staging = tmp_path / "staging" / "outputs"

    remapped = remap_under_root(
        formal,
        kind="output",
        output_root=staging,
        artifact_root=None,
        repo_root=repo,
    )
    assert remapped == (staging / "fireagent_bench_v1" / "seed_curated" / "eval.json").resolve()


def test_remap_under_root_rewrites_formal_artifacts(tmp_path: Path):
    repo = tmp_path / "repo"
    formal = repo / "artifacts" / "fireagent_bench_v1" / "paper" / "reports" / "x.md"
    formal.parent.mkdir(parents=True)
    formal.write_text("#", encoding="utf-8")
    staging = tmp_path / "staging" / "artifacts"

    remapped = remap_under_root(
        formal,
        kind="artifact",
        output_root=None,
        artifact_root=staging,
        repo_root=repo,
    )
    assert remapped == (
        staging / "fireagent_bench_v1" / "paper" / "reports" / "x.md"
    ).resolve()


def test_remap_under_root_noop_when_root_unset(tmp_path: Path):
    repo = tmp_path / "repo"
    formal = repo / "outputs" / "fireagent_bench_v1" / "x.json"
    formal.parent.mkdir(parents=True)
    formal.write_text("{}", encoding="utf-8")

    assert (
        remap_under_root(
            formal,
            kind="output",
            output_root=None,
            artifact_root=None,
            repo_root=repo,
        )
        == formal
    )


def test_remap_under_root_leaves_non_formal_paths(tmp_path: Path):
    repo = tmp_path / "repo"
    other = tmp_path / "elsewhere" / "file.json"
    other.parent.mkdir(parents=True)
    other.write_text("{}", encoding="utf-8")
    staging = tmp_path / "staging" / "outputs"

    assert (
        remap_under_root(
            other,
            kind="output",
            output_root=staging,
            artifact_root=None,
            repo_root=repo,
        )
        == other
    )


def test_remap_under_root_idempotent_for_staging_paths(tmp_path: Path):
    repo = tmp_path / "repo"
    staging = tmp_path / "staging" / "outputs"
    already = staging / "fireagent_bench_v1" / "x.json"
    already.parent.mkdir(parents=True)
    already.write_text("{}", encoding="utf-8")

    remapped = remap_under_root(
        already,
        kind="output",
        output_root=staging,
        artifact_root=None,
        repo_root=repo,
    )
    assert remapped == already.resolve()


def test_remap_generated_path_handles_both_trees(tmp_path: Path):
    from fire_agent_demo.control_planes.evaluation.freeze.path_roots import remap_generated_path

    repo = tmp_path / "repo"
    out_formal = repo / "outputs" / "interop" / "smoke" / "runner"
    art_formal = repo / "artifacts" / "firebench_interop_v1" / "runner"
    out_formal.mkdir(parents=True)
    art_formal.mkdir(parents=True)
    staging_out = tmp_path / "staging" / "outputs"
    staging_art = tmp_path / "staging" / "artifacts"

    assert remap_generated_path(
        out_formal,
        output_root=staging_out,
        artifact_root=staging_art,
        repo_root=repo,
    ) == (staging_out / "interop" / "smoke" / "runner").resolve()
    assert remap_generated_path(
        art_formal,
        output_root=staging_out,
        artifact_root=staging_art,
        repo_root=repo,
    ) == (staging_art / "firebench_interop_v1" / "runner").resolve()
