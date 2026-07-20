"""Path context for freeze validators — staging vs formal roots."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.artifact_paths import (
    PAPER_MANIFESTS_DIR,
    PAPER_REPORTS_DIR,
    REPO_ROOT,
)


@dataclass(frozen=True)
class FreezePathContext:
    """Resolved artifact paths for a freeze validation pass.

    When ``staging`` is true, all paths live under ``root`` (the staging
    primary root). Validators must not mix repo formal reports into staging
    validation.
    """

    root: Path
    reports_dir: Path
    manifests_dir: Path
    outputs_dir: Path
    interop_dir: Path
    resource_run_dir: Path | None = None
    staging: bool = False

    @property
    def summary_path(self) -> Path:
        return self.reports_dir / "fireagent_bench_summary.md"

    @property
    def paper_path(self) -> Path:
        return self.reports_dir / "fireagent_bench_paper_style_report.md"

    @property
    def registry_path(self) -> Path:
        return self.outputs_dir / "result_registry.json"

    @property
    def paper_artifact_manifest(self) -> Path:
        return self.manifests_dir / "paper_artifact_manifest.json"

    @property
    def paper_artifact_manifest_failed(self) -> Path:
        return self.root / "paper_artifact_manifest.failed.json"

    @classmethod
    def formal(cls, repo_root: Path = REPO_ROOT) -> FreezePathContext:
        """Paths under the repository formal artifact trees."""
        return cls(
            root=repo_root,
            reports_dir=PAPER_REPORTS_DIR
            if repo_root == REPO_ROOT
            else repo_root / "artifacts/fireagent_bench_v1/paper/reports",
            manifests_dir=PAPER_MANIFESTS_DIR
            if repo_root == REPO_ROOT
            else repo_root / "artifacts/fireagent_bench_v1/paper/manifests",
            outputs_dir=repo_root / "outputs/fireagent_bench_v1",
            interop_dir=repo_root / "outputs/interop",
            resource_run_dir=repo_root
            / "outputs"
            / "resource_experiments"
            / "freeze_evidence",
            staging=False,
        )

    @classmethod
    def for_staging(cls, primary_root: Path) -> FreezePathContext:
        """Paths under a freeze staging primary root (never repo formal)."""
        primary_root = Path(primary_root)
        return cls(
            root=primary_root,
            reports_dir=primary_root
            / "artifacts"
            / "fireagent_bench_v1"
            / "paper"
            / "reports",
            manifests_dir=primary_root
            / "artifacts"
            / "fireagent_bench_v1"
            / "paper"
            / "manifests",
            outputs_dir=primary_root / "outputs" / "fireagent_bench_v1",
            interop_dir=primary_root / "outputs" / "interop",
            resource_run_dir=primary_root / "resource_run",
            staging=True,
        )

    @classmethod
    def resolve(
        cls,
        *,
        primary_root: Path | None,
        repo_root: Path = REPO_ROOT,
    ) -> FreezePathContext:
        """Prefer staging context when ``primary_root`` is set."""
        if primary_root is not None:
            return cls.for_staging(primary_root)
        return cls.formal(repo_root)
