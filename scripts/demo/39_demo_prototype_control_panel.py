from __future__ import annotations

import argparse
import json
import subprocess
import sys
import textwrap
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
PYTHON_TOKEN = "{python}"


@dataclass(frozen=True)
class DemoEntry:
    demo_id: str
    category_id: str
    category: str
    title: str
    description: str
    command: list[str]
    default_args: list[str]
    safe_by_default: bool
    writes_processed_assets: bool
    requires_llm: bool
    enabled: bool = True
    disabled_reason: str | None = None


CATEGORY_LABELS = {
    "0": "Integrated Prototype Walkthrough",
    "1": "Offline Knowledge Foundation",
    "2": "Static Knowledge Refresh",
    "3": "Online Rule-Evidence-State Fusion",
    "4": "Safety + HITL + LLM Boundary",
    "5": "Evaluation + Ablation",
}

RUN_ALIASES = {
    "integrated": "0.1",
    "e2e": "0.1",
    "end-to-end": "0.1",
    "end_to_end": "0.1",
}


def configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def python_command(script_path: str, *args: str) -> list[str]:
    return [PYTHON_TOKEN, script_path, *args]


def build_demo_registry() -> dict[str, DemoEntry]:
    entries = [
        DemoEntry(
            demo_id="0.1",
            category_id="0",
            category=CATEGORY_LABELS["0"],
            title="Integrated End-to-End Prototype Walkthrough",
            description=(
                "Run one safe-by-default integrated trace over scenario parsing, "
                "rules, evidence, dynamic state, risk/confidence, Agent Brain, "
                "evidence bundle, Safety Checker, HITL, deterministic final response, "
                "optional LLM briefing, output safety, and final fallback."
            ),
            command=python_command("scripts/demo/40_demo_integrated_prototype_walkthrough.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="1.1",
            category_id="1",
            category=CATEGORY_LABELS["1"],
            title="Processed Asset Overview",
            description=(
                "Placeholder for 4A / 4B / 4C processed asset overview. "
                "Kept disabled to avoid adding new scanning logic during consolidation."
            ),
            command=[],
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
            enabled=False,
            disabled_reason=(
                "No stable existing lightweight overview demo is registered yet. "
                "Use docs and processed asset folders for manual inspection."
            ),
        ),
        DemoEntry(
            demo_id="1.2",
            category_id="1",
            category=CATEGORY_LABELS["1"],
            title="KG / GraphRAG-ready Evidence Asset Summary",
            description="Placeholder for evidence_chunks / entities / relations / triples summary.",
            command=[],
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
            enabled=False,
            disabled_reason=(
                "Disabled by default because this control panel should not add "
                "new data scanning logic."
            ),
        ),
        DemoEntry(
            demo_id="2.1",
            category_id="2",
            category=CATEGORY_LABELS["2"],
            title="Static Knowledge Refresh Sampling Dry-run",
            description="Run static source sampling / hash-diff orchestration without persisting outputs.",
            command=python_command("scripts/pipeline/08_static_update_sampling.py"),
            default_args=["--no-persist"],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="2.2",
            category_id="2",
            category=CATEGORY_LABELS["2"],
            title="Static Update Review Queue Dry-run",
            description="Generate review queue in no-LLM and no-persist mode.",
            command=python_command("scripts/pipeline/09_static_update_review_queue.py"),
            default_args=["--no-llm", "--no-persist"],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="2.3",
            category_id="2",
            category=CATEGORY_LABELS["2"],
            title="Approved Ingestion Plan Preview Dry-run",
            description="Preview approved static update ingestion plan without writing processed assets.",
            command=python_command("scripts/pipeline/10_static_update_ingestion_plan.py"),
            default_args=["--no-persist"],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="3.1",
            category_id="3",
            category=CATEGORY_LABELS["3"],
            title="Dynamic State DB",
            description="Run dynamic state database showcase.",
            command=python_command("scripts/demo/29_demo_dynamic_state_db.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="3.2",
            category_id="3",
            category=CATEGORY_LABELS["3"],
            title="Occupancy Dynamic Tool",
            description="Show dynamic occupancy tool behavior.",
            command=python_command("scripts/demo/31_demo_occupancy_dynamic_tool.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="3.3",
            category_id="3",
            category=CATEGORY_LABELS["3"],
            title="Risk / Confidence Assessment",
            description="Run deterministic evidence-state-aware risk assessment.",
            command=python_command("scripts/demo/32_demo_risk_assessment.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="3.4",
            category_id="3",
            category=CATEGORY_LABELS["3"],
            title="Threshold-triggered Event Simulation",
            description="Show threshold-triggered dynamic event simulation.",
            command=python_command("scripts/demo/33_demo_threshold_event_simulation.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="3.5",
            category_id="3",
            category=CATEGORY_LABELS["3"],
            title="GraphRAG Evidence Traceability",
            description="Run action-level evidence trace and bundle showcase.",
            command=python_command("scripts/demo/38_demo_graphrag_evidence_trace.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="3.6",
            category_id="3",
            category=CATEGORY_LABELS["3"],
            title="Secure Full Pipeline",
            description=(
                "Run secure full pipeline showcase. This is still a research demo, "
                "not real-world execution authorization."
            ),
            command=python_command("scripts/demo/23_demo_secure_full_pipeline.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="4.1",
            category_id="4",
            category=CATEGORY_LABELS["4"],
            title="Safety Checker",
            description="Run Safety Checker boundary demo.",
            command=python_command("scripts/demo/16_demo_safety_checker.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="4.2",
            category_id="4",
            category=CATEGORY_LABELS["4"],
            title="Human-in-the-loop",
            description="Run HITL requirement demo.",
            command=python_command("scripts/demo/17_demo_human_in_the_loop.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="4.3",
            category_id="4",
            category=CATEGORY_LABELS["4"],
            title="LLM Briefing",
            description="Optional LLM briefing demo. Skipped unless --allow-llm is provided.",
            command=python_command("scripts/demo/25_demo_llm_briefing.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=True,
        ),
        DemoEntry(
            demo_id="4.4",
            category_id="4",
            category=CATEGORY_LABELS["4"],
            title="LLM Agent Brain",
            description="Optional constrained LLM Agent Brain demo. Skipped unless --allow-llm is provided.",
            command=python_command("scripts/demo/26_demo_llm_agent_brain.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=True,
        ),
        DemoEntry(
            demo_id="4.5",
            category_id="4",
            category=CATEGORY_LABELS["4"],
            title="LLM Output Safety",
            description="Optional LLM output safety boundary demo. Skipped unless --allow-llm is provided.",
            command=python_command("scripts/demo/28_demo_llm_output_safety.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=True,
        ),
        DemoEntry(
            demo_id="5.1",
            category_id="5",
            category=CATEGORY_LABELS["5"],
            title="Scenario Matrix",
            description="Run scenario matrix showcase.",
            command=python_command("scripts/demo/34_demo_scenario_matrix.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
        ),
        DemoEntry(
            demo_id="5.2",
            category_id="5",
            category=CATEGORY_LABELS["5"],
            title="Evaluation Ablation",
            description="Optional ablation evaluation demo.",
            command=python_command("scripts/demo/36_demo_evaluation_ablation.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
            enabled=False,
            disabled_reason=(
                "Disabled in the control panel to keep the default showcase compact. "
                "Run scripts/demo/36_demo_evaluation_ablation.py directly if needed."
            ),
        ),
        DemoEntry(
            demo_id="5.3",
            category_id="5",
            category=CATEGORY_LABELS["5"],
            title="Compact Evaluation Report",
            description="Optional compact evaluation report demo.",
            command=python_command("scripts/demo/37_demo_compact_evaluation_report.py"),
            default_args=[],
            safe_by_default=True,
            writes_processed_assets=False,
            requires_llm=False,
            enabled=False,
            disabled_reason=(
                "Disabled in the control panel to avoid writing report artifacts during the default showcase. "
                "Run scripts/demo/37_demo_compact_evaluation_report.py directly if needed."
            ),
        ),
    ]
    return {entry.demo_id: entry for entry in entries}


def resolve_run_target(run_target: str) -> str:
    normalized = run_target.strip().lower()
    return RUN_ALIASES.get(normalized, run_target.strip())


def resolve_command(
    entry: DemoEntry,
    *,
    allow_llm: bool = False,
    allow_persist: bool = False,
    simulate_human_approval: bool = False,
) -> list[str]:
    command = [sys.executable if part == PYTHON_TOKEN else part for part in entry.command]
    args = list(entry.default_args)
    if entry.demo_id == "0.1":
        if allow_llm:
            args.append("--allow-llm")
        if simulate_human_approval:
            args.append("--simulate-human-approval")
        if allow_persist:
            args.append("--allow-persist")
    return command + args


def compact_entry(entry: DemoEntry) -> dict[str, Any]:
    return {
        "demo_id": entry.demo_id,
        "category_id": entry.category_id,
        "category": entry.category,
        "title": entry.title,
        "description": entry.description,
        "command": resolve_command(entry) if entry.command else [],
        "safe_by_default": entry.safe_by_default,
        "writes_processed_assets": entry.writes_processed_assets,
        "requires_llm": entry.requires_llm,
        "enabled": entry.enabled,
        "disabled_reason": entry.disabled_reason,
    }


def list_demos(registry: dict[str, DemoEntry], *, category_id: str | None = None) -> dict[str, Any]:
    entries = [
        compact_entry(entry)
        for entry in registry.values()
        if category_id is None or entry.category_id == category_id
    ]
    return {
        "stage": "prototype_demo_control_panel_v1",
        "mode": "list_demos",
        "category_id": category_id,
        "demo_count": len(entries),
        "recommended_top_level_entrypoint": "python scripts/showcase_prototype.py --list",
        "safe_by_default": True,
        "real_world_execution_allowed": False,
        "entries": entries,
    }


def run_full_walkthrough() -> dict[str, Any]:
    return {
        "stage": "prototype_demo_control_panel_v1",
        "mode": "full_prototype_walkthrough",
        "prototype_positioning": {
            "framework": "Rule-Evidence-State Fusion + Safety-Constrained Agent",
            "research_demo_only": True,
            "real_world_execution_allowed": False,
        },
        "recommended_top_level_entrypoint": "python scripts/showcase_prototype.py --run full",
        "recommended_executable_entrypoint": "python scripts/showcase_prototype.py --run integrated",
        "internal_control_panel_entrypoint": "python scripts/demo/39_demo_prototype_control_panel.py --run full",
        "covered_capabilities": {
            "integrated_walkthrough": True,
            "static_knowledge_refresh": True,
            "dynamic_reg": True,
            "risk_confidence_assessment": True,
            "safety_checker_hitl": True,
            "constrained_llm_boundary": True,
            "evidence_traceability": True,
            "evaluation_ablation": True,
            "crypto_auth_audit_key_management": True,
        },
        "recommended_demo_path": [
            "0.1 Integrated end-to-end prototype walkthrough",
            "Static Knowledge Refresh dry-run",
            "Dynamic State / Threshold Event",
            "Risk / Confidence Assessment",
            "Agent Brain / Evidence Bundle",
            "Safety Checker / HITL",
            "Optional LLM Briefing + Output Safety",
            "Scenario Matrix / Ablation",
        ],
        "recommended_demo_ids": [
            "0.1",
            "2.1",
            "2.2",
            "2.3",
            "3.1",
            "3.4",
            "3.3",
            "3.5",
            "4.1",
            "4.2",
            "4.3",
            "4.5",
            "5.1",
        ],
        "safety_boundary": {
            "no_real_world_execution_authorization": True,
            "llm_is_optional_briefing_only": True,
            "static_refresh_is_dry_run_by_default": True,
            "processed_assets_not_modified_by_control_panel": True,
            "no_automatic_ingestion": True,
            "no_ui_server_started": True,
            "no_neo4j_or_vector_database_started": True,
        },
        "notes": [
            "Full walkthrough is a compact methodology route summary.",
            "Use --run integrated or --run 0.1 for the executable integrated trace.",
            "LLM demos are skipped unless --allow-llm is explicitly provided.",
            "Static refresh demos are registered with --no-persist / --no-llm where applicable.",
        ],
    }


def run_demo_entry(
    entry: DemoEntry,
    *,
    allow_llm: bool = False,
    allow_persist: bool = False,
    simulate_human_approval: bool = False,
    compact: bool = True,
    full_json: bool = False,
) -> dict[str, Any]:
    base = {
        "stage": "prototype_demo_control_panel_v1",
        "mode": "run_demo_entry",
        "demo_id": entry.demo_id,
        "title": entry.title,
        "category": entry.category,
        "research_demo_only": True,
        "real_world_execution_allowed": False,
        "safe_by_default": entry.safe_by_default,
        "requires_llm": entry.requires_llm,
        "writes_processed_assets": entry.writes_processed_assets,
    }
    if not entry.enabled:
        return {**base, "status": "disabled", "reason": entry.disabled_reason}
    if entry.requires_llm and not allow_llm:
        return {
            **base,
            "status": "skipped",
            "reason": "This demo is marked requires_llm=True. Re-run with --allow-llm to execute it explicitly.",
        }
    if entry.writes_processed_assets and not allow_persist:
        return {
            **base,
            "status": "blocked",
            "reason": "This demo is marked writes_processed_assets=True. Re-run with --allow-persist only if this is intentional.",
        }

    command = resolve_command(
        entry,
        allow_llm=allow_llm,
        allow_persist=allow_persist,
        simulate_human_approval=simulate_human_approval,
    )
    if not command:
        return {**base, "status": "disabled", "reason": "No command is registered."}

    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
        encoding="utf-8",
        errors="replace",
    )
    stdout = completed.stdout or ""
    stderr = completed.stderr or ""
    result: dict[str, Any] = {
        **base,
        "status": "completed" if completed.returncode == 0 else "failed",
        "returncode": completed.returncode,
        "command": command,
        "safety_boundary": {
            "no_real_world_execution_authorization": True,
            "control_panel_did_not_modify_processed_assets": not entry.writes_processed_assets,
            "llm_allowed_for_this_run": allow_llm,
            "persist_allowed_for_this_run": allow_persist,
        },
    }
    if full_json:
        result["stdout"] = stdout
        result["stderr"] = stderr
    elif compact:
        result["stdout_tail"] = stdout[-2000:]
        result["stderr_tail"] = stderr[-2000:]
    else:
        result["stdout"] = stdout
        result["stderr"] = stderr
    return result


def print_json(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def category_menu_text() -> str:
    return textwrap.dedent(
        """
        Prototype Demo Control Panel v1

        0. Full Prototype Walkthrough / 推荐汇报路线
        1. Offline Knowledge Foundation / 离线知识底座
        2. Static Knowledge Refresh / 静态知识刷新
        3. Online Rule-Evidence-State Fusion / 在线规则-证据-状态融合
        4. Safety + HITL + LLM Boundary / 安全边界与 LLM
        5. Evaluation + Ablation / 评估与消融
        6. List available demos / 列出所有 demo
        7. Exit
        """
    ).strip()


def interactive_menu(
    registry: dict[str, DemoEntry],
    *,
    allow_llm: bool,
    allow_persist: bool,
    simulate_human_approval: bool,
    compact: bool,
    full_json: bool,
) -> None:
    while True:
        print()
        print(category_menu_text())
        choice = input("\nSelect an option: ").strip()
        if choice == "0":
            print_json(run_full_walkthrough())
        elif choice in CATEGORY_LABELS and choice != "0":
            print_json(list_demos(registry, category_id=choice))
            demo_id = input("\nEnter demo id to run, or press Enter to return: ").strip()
            if demo_id:
                resolved_demo_id = resolve_run_target(demo_id)
                entry = registry.get(resolved_demo_id)
                if entry is None:
                    print_json({"stage": "prototype_demo_control_panel_v1", "status": "not_found", "demo_id": demo_id})
                else:
                    print_json(
                        run_demo_entry(
                            entry,
                            allow_llm=allow_llm,
                            allow_persist=allow_persist,
                            simulate_human_approval=simulate_human_approval,
                            compact=compact,
                            full_json=full_json,
                        )
                    )
        elif choice == "6":
            print_json(list_demos(registry))
        elif choice == "7":
            print("Exit.")
            return
        else:
            print("Unknown option.")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Safe-by-default showcase launcher for the fire-agent-demo research prototype."
    )
    parser.add_argument("--list", action="store_true", help="List all registered demo entries.")
    parser.add_argument("--run", default=None, help="Run 'full', 'integrated', or a concrete demo id such as 3.3.")
    parser.add_argument("--category", default=None, help="List a category by id: 0, 1, 2, 3, 4, or 5.")
    parser.add_argument("--compact", action="store_true", default=True, help="Output compact summary. Enabled by default.")
    parser.add_argument("--full-json", action="store_true", help="Include full stdout/stderr from called demo.")
    parser.add_argument("--yes", action="store_true", help="Non-interactive confirmation flag. This never bypasses safety gates.")
    parser.add_argument("--allow-llm", action="store_true", help="Explicitly allow demos or integrated briefing that use LLM.")
    parser.add_argument("--allow-persist", action="store_true", help="Explicitly allow demos marked writes_processed_assets=True.")
    parser.add_argument(
        "--simulate-human-approval",
        action="store_true",
        help="Forward controlled demo HITL approval to the integrated walkthrough.",
    )
    return parser.parse_args()


def main() -> None:
    configure_utf8_stdout()
    args = parse_args()
    registry = build_demo_registry()
    if args.list:
        print_json(list_demos(registry))
        return
    if args.category is not None:
        print_json(list_demos(registry, category_id=str(args.category)))
        return
    if args.run:
        run_target = resolve_run_target(str(args.run))
        if run_target == "full":
            print_json(run_full_walkthrough())
            return
        entry = registry.get(run_target)
        if entry is None:
            print_json(
                {
                    "stage": "prototype_demo_control_panel_v1",
                    "status": "not_found",
                    "demo_id": str(args.run),
                    "resolved_demo_id": run_target,
                    "available_demo_ids": sorted(registry),
                }
            )
            return
        print_json(
            run_demo_entry(
                entry,
                allow_llm=args.allow_llm,
                allow_persist=args.allow_persist,
                simulate_human_approval=args.simulate_human_approval,
                compact=args.compact,
                full_json=args.full_json,
            )
        )
        return
    interactive_menu(
        registry,
        allow_llm=args.allow_llm,
        allow_persist=args.allow_persist,
        simulate_human_approval=args.simulate_human_approval,
        compact=args.compact,
        full_json=args.full_json,
    )


if __name__ == "__main__":
    main()
