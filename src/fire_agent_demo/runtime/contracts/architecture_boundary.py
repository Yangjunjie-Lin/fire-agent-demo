"""Repository scanner for the single model-provider import boundary."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path

from fire_agent_demo.runtime.contracts.stage_registry import MODEL_BACKED_ONLINE_STAGES


PROVIDER_MODULES = (
    "openai",
    "anthropic",
    "google.generativeai",
)
ALLOWED_PROVIDER_IMPORT_PATHS = frozenset(
    {
        "src/fire_agent_demo/shared/llm/client.py",
        # Shared SDK-path capability probe (evaluation only; not a runtime stage).
        "src/fire_agent_demo/shared/llm/probe.py",
    }
)
RUNTIME_SECRET_SCAN_PREFIXES = (
    "src/fire_agent_demo/runtime/",
    "src/fire_agent_demo/control_planes/scenario_runner/",
)
ALLOWED_RUNTIME_SECRET_PATH_PREFIXES = (
    "src/fire_agent_demo/runtime/stages/decision/agent_brain/",
)
FORBIDDEN_RUNTIME_STRINGS = (
    "SILICONFLOW_API_KEY",
    "LLM_API_KEY",
    "LLM_BASE_URL",
    "LLM_MODEL",
    "LLM_PROVIDER_ID",
    "DEEPEVAL_JUDGE_API_KEY",
    "OPENAI_API_KEY",
    "api.siliconflow.cn",
    "api.openai.com",
    "api.anthropic.com",
)


@dataclass(frozen=True, slots=True)
class BoundaryScanFinding:
    path: str
    line: int
    reason: str


def _module_names(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if isinstance(node, ast.ImportFrom):
        return [str(node.module or "")]
    return []


def scan_single_llm_boundary(repo_root: Path) -> list[BoundaryScanFinding]:
    """Scan every production/script Python file without importing it."""

    findings: list[BoundaryScanFinding] = []
    paths = sorted(
        list((repo_root / "src").rglob("*.py"))
        + list((repo_root / "scripts").rglob("*.py"))
    )
    for path in paths:
        relative = path.relative_to(repo_root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                for module in _module_names(node):
                    if any(
                        module == provider or module.startswith(provider + ".")
                        for provider in PROVIDER_MODULES
                    ) and relative not in ALLOWED_PROVIDER_IMPORT_PATHS:
                        findings.append(
                            BoundaryScanFinding(
                                relative,
                                getattr(node, "lineno", 0),
                                f"forbidden provider/client import: {module}",
                            )
                        )
            if (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and relative.startswith(RUNTIME_SECRET_SCAN_PREFIXES)
                and not relative.startswith(ALLOWED_RUNTIME_SECRET_PATH_PREFIXES)
                and relative
                != "src/fire_agent_demo/runtime/contracts/architecture_boundary.py"
                and relative not in ALLOWED_PROVIDER_IMPORT_PATHS
            ):
                for marker in FORBIDDEN_RUNTIME_STRINGS:
                    if marker in node.value:
                        findings.append(
                            BoundaryScanFinding(
                                relative,
                                getattr(node, "lineno", 0),
                                f"forbidden model endpoint/key access marker: {marker}",
                            )
                        )
    return findings


__all__ = [
    "ALLOWED_PROVIDER_IMPORT_PATHS",
    "BoundaryScanFinding",
    "MODEL_BACKED_ONLINE_STAGES",
    "scan_single_llm_boundary",
]
