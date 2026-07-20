"""Documentation link and legacy-path hygiene checks."""

from __future__ import annotations

import re
from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT
from scripts.maintenance.check_documentation_links import (
    build_documentation_report,
)

FORBIDDEN_ACTIVE_REFS = [
    "scripts/_core_pipeline.py",
    "scripts/integration/03_run_layer3_full_pipeline.py",
    "scripts/evaluation/reproduce_paper_artifacts.py",
    "scripts/evaluation/01_run_scenario_matrix.py",
    "scripts/evaluation/02_run_ablation.py",
    "scripts/evaluation/03_export_evaluation_report.py",
    "run_external_holdout_test.py",
    "src/fire_agent_demo/agent/semantic_adapter.py",
    "src/fire_agent_demo/agent/supervisor.py",
]

# Historical research logs may mention old paths; active guides must not.
ACTIVE_DOC_GLOBS = (
    "README.md",
    "README.zh-CN.md",
    "scripts/README.md",
    "docs/README.md",
    "docs/en/README.md",
    "docs/zh-CN/README.md",
    "docs/zh-CN/00-*.md",
    "docs/zh-CN/01-*.md",
    "docs/zh-CN/02-*.md",
    "docs/zh-CN/03-*.md",
    "docs/zh-CN/04-*.md",
    "docs/zh-CN/05-*.md",
    "docs/zh-CN/06-*.md",
    "docs/en/00-*.md",
    "docs/en/01-*.md",
    "docs/en/02-*.md",
    "docs/en/03-*.md",
    "docs/en/04-*.md",
    "docs/en/05-*.md",
    "docs/en/06-*.md",
    "docs/en/evaluation/fireagent_bench/*.md",
    "docs/zh-CN/evaluation/**/*.md",
)

CANONICAL_SCRIPTS = [
    "scripts/run_scenario.py",
    "scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py",
    "scripts/evaluation/fireagent_bench/compare_methods.py",
]


def _iter_active_docs() -> list[Path]:
    files: list[Path] = []
    for pattern in ACTIVE_DOC_GLOBS:
        files.extend(REPO_ROOT.glob(pattern))
    # Deduplicate
    return sorted({p.resolve() for p in files if p.is_file()})


def test_canonical_scripts_exist() -> None:
    for relative in CANONICAL_SCRIPTS:
        assert (REPO_ROOT / relative).is_file(), relative


def test_active_docs_avoid_forbidden_legacy_paths() -> None:
    offenders: list[str] = []
    for path in _iter_active_docs():
        text = path.read_text(encoding="utf-8")
        # Allow explicit "removed / deprecated" callouts.
        for needle in FORBIDDEN_ACTIVE_REFS:
            if needle not in text:
                continue
            for line in text.splitlines():
                if needle not in line:
                    continue
                lowered = line.lower()
                if any(
                    marker in lowered
                    for marker in (
                        "removed",
                        "deprecated",
                        "deleted",
                        "不得再",
                        "已删除",
                        "已废弃",
                        "forbidden",
                        "no longer",
                    )
                ):
                    continue
                offenders.append(f"{path.relative_to(REPO_ROOT)}: {line.strip()}")
    assert not offenders, "active docs still recommend legacy paths:\n" + "\n".join(offenders)


def test_readmes_state_no_finetuning() -> None:
    en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    zh = (REPO_ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
    assert "does not train or fine-tune foundation language models" in en
    assert "不训练或微调基础大语言模型" in zh


def test_architecture_source_exists() -> None:
    path = REPO_ROOT / "docs/zh-CN/01-系统架构.md"
    text = path.read_text(encoding="utf-8")
    assert "SAFE-Router" in text
    assert "MODEL_BACKED_ONLINE_STAGES" in text
    assert "scripts/run_scenario.py" in text
    assert "scripts/_core_pipeline.py" not in text


def test_no_external_holdout_mislabel_in_active_guides() -> None:
    """Reject affirmative mislabels; allow explicit denials."""
    window = re.compile(
        r"legacy_internal_aggregate.{0,60}external\s+holdout|"
        r"external\s+holdout.{0,60}legacy_internal_aggregate",
        re.I | re.S,
    )
    negation = re.compile(r"\bnot\b|≠|不是|never|do not|don't|mislabel|formerly|no longer", re.I)
    for path in _iter_active_docs():
        text = path.read_text(encoding="utf-8")
        for match in window.finditer(text):
            snippet = match.group(0)
            assert negation.search(snippet), f"mislabel in {path}: {snippet!r}"


def test_canonical_documentation_contract() -> None:
    report = build_documentation_report()
    assert report["metrics"] == {
        "architecture_diagram_drift_count": 0,
        "broken_document_link_count": 0,
        "duplicate_canonical_architecture_document_count": 0,
        "stale_deleted_path_reference_count": 0,
    }
