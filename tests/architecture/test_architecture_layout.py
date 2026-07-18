from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT
from scripts.maintenance.check_canonical_architecture import (
    build_architecture_report,
)


REQUIRED_DIRECTORIES = (
    "src/fire_agent_demo/runtime/contracts",
    "src/fire_agent_demo/runtime/pipeline",
    "src/fire_agent_demo/runtime/stages/input",
    "src/fire_agent_demo/runtime/stages/routing",
    "src/fire_agent_demo/runtime/stages/context",
    "src/fire_agent_demo/runtime/stages/risk",
    "src/fire_agent_demo/runtime/stages/decision/agent_brain",
    "src/fire_agent_demo/runtime/stages/decision/escp",
    "src/fire_agent_demo/runtime/stages/safety/checker",
    "src/fire_agent_demo/runtime/stages/safety/hitl",
    "src/fire_agent_demo/runtime/stages/output/composer",
    "src/fire_agent_demo/runtime/stages/output/final_gate",
    "src/fire_agent_demo/runtime/stages/output/contracts",
    "src/fire_agent_demo/shared",
    "src/fire_agent_demo/control_planes/evaluation",
    "src/fire_agent_demo/control_planes/scenario_runner",
    "src/fire_agent_demo/control_planes/resource_admin",
    "src/fire_agent_demo/control_planes/resource_refresh",
    "src/fire_agent_demo/compatibility",
    "schemas/runtime/safety",
    "schemas/runtime/output",
    "configs/runtime/stages",
    "benchmarks/assurance/safety",
    "benchmarks/assurance/release",
    "scripts/evaluation/assurance",
)


def test_canonical_layout_exists() -> None:
    missing = [
        relative
        for relative in REQUIRED_DIRECTORIES
        if not (REPO_ROOT / relative).is_dir()
    ]
    assert missing == []


def test_stage_contracts_have_one_source() -> None:
    report = build_architecture_report()
    assert report["metrics"]["duplicate_stage_contract_source_count"] == 0


def test_legacy_milestone_test_directories_are_absent() -> None:
    old = (
        "tests/safety_checker_m2",
        "tests/composer_final_gate_m3",
        "tests/modules",
        "tests/pipeline",
        "tests/rules",
        "tests/retrieval",
        "tests/dynamic_state",
        "tests/escp",
    )
    tracked = {
        item.replace("\\", "/")
        for item in __import__("subprocess")
        .check_output(
            ["git", "ls-files", "--", *old],
            cwd=REPO_ROOT,
            text=True,
        )
        .splitlines()
    }
    assert tracked == set()
