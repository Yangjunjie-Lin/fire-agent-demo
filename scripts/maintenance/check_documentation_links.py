"""Validate the canonical Canonical Architecture Consolidation documentation narrative and repository links."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import unquote

_BOOTSTRAP_ROOT = Path(__file__).resolve().parents[2]
if str(_BOOTSTRAP_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_BOOTSTRAP_ROOT / "src"))

from fire_agent_demo.shared.paths import REPO_ROOT  # noqa: E402


DEFAULT_OUTPUT = (
    REPO_ROOT
    / "outputs"
    / "architecture_consolidation"
    / "documentation_report.json"
)
CANONICAL_EN = {
    "00-project-overview.md",
    "01-system-architecture.md",
    "02-data-and-resources.md",
    "03-module-code-map.md",
    "04-running-and-testing.md",
    "05-evaluation-and-reproducibility.md",
    "06-demo-and-presentation-guide.md",
    "07-resource-configuration-and-large-scale-experiments.md",
}
CANONICAL_ZH = {
    "00-项目概览.md",
    "01-系统架构.md",
    "02-数据与资源基础.md",
    "03-模块与代码映射.md",
    "04-运行与测试.md",
    "05-评估与复现.md",
    "06-演示与汇报指南.md",
    "07-资源配置与大规模实验.md",
}
DELETED_DOCUMENTS = {
    "docs/en/00-overview.md",
    "docs/en/01-architecture.md",
    "docs/en/02-data-foundation.md",
    "docs/en/03-agent-pipeline.md",
    "docs/en/04-secure-pipeline.md",
    "docs/en/05-demo-guide.md",
    "docs/en/06-development-guide.md",
    "docs/en/07-dynamic-reg-design.md",
    "docs/en/08-resource-admin-control-plane.md",
    "docs/en/architecture_convergence_m1.md",
    "docs/en/safety_checker_m2.md",
    "docs/en/composer_final_gate_m3.md",
    "docs/en/generic_llm_interface_v1.md",
    "docs/zh-CN/02-方法论与研究叙事.md",
    "docs/zh-CN/03-创新点与模块映射.md",
    "docs/zh-CN/08-资源可视化管理控制面板.md",
    "docs/zh-CN/架构预收敛Authority and Contract Foundation.md",
    "docs/zh-CN/Safety-Checker-M2.md",
    "docs/zh-CN/Composer-Final-Gate-M3.md",
    "docs/zh-CN/generic_llm_interface_v1.md",
}
STALE_PATHS = (
    "src/fire_agent_demo/agent/",
    "src/fire_agent_demo/assessment/",
    "src/fire_agent_demo/composition/",
    "src/fire_agent_demo/safe_router/",
    "src/fire_agent_demo/pipeline/",
    "src/fire_agent_demo/input/",
    "src/fire_agent_demo/evaluation/",
    "src/fire_agent_demo/scenario_runner/",
    "src/fire_agent_demo/resource_admin/",
    "schemas/safety_checker_m2/",
    "schemas/composer_final_gate_m3/",
    "configs/safety/",
    "configs/composer_final_gate_m3/",
    "benchmarks/safety_checker_m2/",
    "benchmarks/composer_final_gate_m3/",
    "scripts/evaluation/safety_checker_m2/",
    "scripts/evaluation/composer_final_gate_m3/",
    *sorted(DELETED_DOCUMENTS),
)
LINK_PATTERN = re.compile(r"!?\[[^\]]*\]\(([^)]+)\)")
ARCHITECTURE_SEQUENCE = (
    "Raw Scenario Input",
    "Input Canonicalization",
    "Incident Parsing",
    "SAFE-Router",
    "Normative Rule Context / Knowledge-Evidence Context / Operational State Context",
    "Rule–Evidence–State Fusion",
    "Risk + Confidence Assessment",
    "Agent Brain",
    "ESCP Planning + Verification",
    "Safety Checker",
    "HITL Gate",
    "Deterministic Composer",
    "Final Gate",
    "User-Visible Briefing or Blocked Response",
)


def _active_documents() -> list[Path]:
    roots = (
        REPO_ROOT / "README.md",
        REPO_ROOT / "README.zh-CN.md",
        REPO_ROOT / "scripts" / "README.md",
        REPO_ROOT / "docs" / "README.md",
    )
    files = [path for path in roots if path.is_file()]
    for root in (REPO_ROOT / "docs", REPO_ROOT / "benchmarks"):
        files.extend(
            path
            for path in root.rglob("*.md")
            if "archive" not in path.relative_to(REPO_ROOT).parts
        )
    return sorted(set(files))


def _relative(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def _link_target(raw: str) -> str:
    target = raw.strip()
    if target.startswith("<") and ">" in target:
        target = target[1 : target.index(">")]
    elif " " in target:
        target = target.split(" ", 1)[0]
    return unquote(target.split("#", 1)[0].split("?", 1)[0])


def _broken_links(paths: Iterable[Path]) -> list[dict[str, str]]:
    findings: list[dict[str, str]] = []
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for raw in LINK_PATTERN.findall(text):
            target = _link_target(raw)
            if (
                not target
                or target.startswith(("http://", "https://", "mailto:", "data:"))
            ):
                continue
            candidate = (path.parent / target).resolve()
            if not candidate.exists():
                findings.append(
                    {
                        "document": _relative(path),
                        "target": raw,
                    }
                )
    return findings


def _stale_references(paths: Iterable[Path]) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    milestone_summary = "docs/research/architecture-convergence-milestones.md"
    for path in paths:
        relative = _relative(path)
        text = path.read_text(encoding="utf-8")
        for line_number, line in enumerate(text.splitlines(), start=1):
            for stale in STALE_PATHS:
                if stale not in line:
                    continue
                if relative == milestone_summary:
                    continue
                findings.append(
                    {
                        "document": relative,
                        "line": line_number,
                        "stale_path": stale,
                    }
                )
    return findings


def _duplicate_documents() -> list[str]:
    findings: list[str] = []
    for directory, expected in (
        (REPO_ROOT / "docs" / "en", CANONICAL_EN),
        (REPO_ROOT / "docs" / "zh-CN", CANONICAL_ZH),
    ):
        actual = {
            path.name for path in directory.glob("*.md") if path.name != "README.md"
        }
        findings.extend(
            f"{directory.relative_to(REPO_ROOT).as_posix()}/{name}"
            for name in sorted(actual - expected)
        )
        findings.extend(
            f"missing:{directory.relative_to(REPO_ROOT).as_posix()}/{name}"
            for name in sorted(expected - actual)
        )
    return findings


def _diagram_drift() -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    for relative in (
        "docs/en/01-system-architecture.md",
        "docs/zh-CN/01-系统架构.md",
    ):
        text = (REPO_ROOT / relative).read_text(encoding="utf-8")
        positions = [text.find(stage) for stage in ARCHITECTURE_SEQUENCE]
        if any(position < 0 for position in positions) or positions != sorted(positions):
            findings.append(
                {
                    "document": relative,
                    "missing_or_out_of_order": [
                        stage
                        for stage, position in zip(ARCHITECTURE_SEQUENCE, positions)
                        if position < 0
                    ],
                }
            )
    return findings


def build_documentation_report() -> dict[str, Any]:
    documents = _active_documents()
    broken = _broken_links(documents)
    stale = _stale_references(documents)
    duplicates = _duplicate_documents()
    diagram_drift = _diagram_drift()
    metrics = {
        "broken_document_link_count": len(broken),
        "stale_deleted_path_reference_count": len(stale),
        "duplicate_canonical_architecture_document_count": len(duplicates),
        "architecture_diagram_drift_count": len(diagram_drift),
    }
    return {
        "schema_version": "architecture-convergence-m4-documentation-report-v1",
        "active_document_count": len(documents),
        "canonical_english_document_count": len(CANONICAL_EN),
        "canonical_chinese_document_count": len(CANONICAL_ZH),
        "metrics": metrics,
        "findings": {
            "broken_links": broken,
            "stale_references": stale,
            "duplicate_or_missing_canonical_documents": duplicates,
            "architecture_diagram_drift": diagram_drift,
        },
    }


def main() -> int:
    report = build_documentation_report()
    DEFAULT_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_OUTPUT.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(report["metrics"], indent=2, sort_keys=True))
    return 1 if any(report["metrics"].values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
