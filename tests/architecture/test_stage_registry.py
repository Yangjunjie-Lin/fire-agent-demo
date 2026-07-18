from __future__ import annotations

import ast
from pathlib import Path

from fire_agent_demo.runtime.contracts.architecture_boundary import (
    MODEL_BACKED_ONLINE_STAGES as ARCHITECTURE_MODEL_STAGES,
)
from fire_agent_demo.runtime.contracts.invariants import ALLOWED_LLM_CALLERS
from fire_agent_demo.runtime.pipeline.orchestrator import run_full_pipeline
from fire_agent_demo.runtime.contracts.stage_contracts import (
    EXPECTED_PIPELINE_ORDER,
    STAGE_OUTPUT_CONTRACTS_V1 as CONTRACT_OUTPUTS,
)
from fire_agent_demo.runtime.contracts.stage_registry import (
    CANONICAL_PIPELINE_ORDER_V1,
    EXTERNAL_CONTROL_PLANES,
    MODEL_BACKED_ONLINE_STAGES,
    STAGE_OUTPUT_CONTRACTS_V1,
)


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_registry_is_the_only_literal_source_of_canonical_pipeline_order() -> None:
    matches: list[str] = []
    expected = list(CANONICAL_PIPELINE_ORDER_V1)
    for path in (REPO_ROOT / "src").rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.List, ast.Tuple)):
                continue
            values = [
                item.value
                for item in node.elts
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            ]
            if values == expected:
                matches.append(path.relative_to(REPO_ROOT).as_posix())

    assert matches == ["src/fire_agent_demo/runtime/contracts/stage_registry.py"]


def test_orchestrator_and_stage_contracts_share_registry_objects() -> None:
    result = run_full_pipeline(
        "An evacuation route is blocked and people may be trapped in smoke.",
        agent_brain_mode="deterministic",
    )

    assert result["pipeline_order"] == list(CANONICAL_PIPELINE_ORDER_V1)
    assert EXPECTED_PIPELINE_ORDER is CANONICAL_PIPELINE_ORDER_V1
    assert CONTRACT_OUTPUTS is STAGE_OUTPUT_CONTRACTS_V1


def test_only_agent_brain_is_model_backed_online() -> None:
    assert MODEL_BACKED_ONLINE_STAGES == frozenset({"agent_brain"})
    assert ALLOWED_LLM_CALLERS is MODEL_BACKED_ONLINE_STAGES
    assert ARCHITECTURE_MODEL_STAGES is MODEL_BACKED_ONLINE_STAGES


def test_external_planes_are_not_online_action_authorities() -> None:
    assert "pipeline_supervisor" in EXTERNAL_CONTROL_PLANES
    assert EXTERNAL_CONTROL_PLANES["deepeval"] == (
        "external_evaluator",
        "not_online_pipeline_stage",
        "not_action_authority",
    )
    assert "resource_admin_static_refresh" in EXTERNAL_CONTROL_PLANES
