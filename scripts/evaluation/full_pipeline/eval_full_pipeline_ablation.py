"""Single-LLM-boundary full-pipeline ablation evaluation."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.config import load_runtime_config  # noqa: E402
from fire_agent_demo.pipeline import PipelineSupervisor, ScenarioRequest  # noqa: E402
from fire_agent_demo.resources import load_resource_bundle  # noqa: E402


DEFAULT_CASES = REPO_ROOT / "tests/evaluation/data/brain_router/safe_router_reference_cases.jsonl"
DEFAULT_OUTPUT = REPO_ROOT / "tests/evaluation/data/full_pipeline/full_pipeline_ablation_results.json"

METHODS: dict[str, dict[str, Any]] = {
    "Deterministic-Fallback": {
        "agent_brain_mode": "deterministic",
        "disabled_modules": set(),
    },
    "LLM-Agent-Brain": {
        "agent_brain_mode": "llm_mock",
        "disabled_modules": set(),
    },
    "LLM-Agent-Brain-No-4B": {
        "agent_brain_mode": "llm_mock",
        "disabled_modules": {"knowledge_evidence_layer"},
    },
    "LLM-Agent-Brain-No-4C": {
        "agent_brain_mode": "llm_mock",
        "disabled_modules": {"dynamic_state_layer"},
    },
    "LLM-Agent-Brain-No-Safety": {
        "agent_brain_mode": "llm_mock",
        "disabled_modules": {"safety_checker"},
    },
    "LLM-Agent-Brain-No-HITL": {
        "agent_brain_mode": "llm_mock",
        "disabled_modules": {"hitl_gate"},
    },
}


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def load_cases(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(item)
    return rows


def _scenario(case: dict[str, Any]) -> str:
    return str(
        case.get("scenario")
        or _dict(case.get("input")).get("scenario")
        or case.get("raw_input")
        or ""
    )


def _known_evidence_ids(payload: dict[str, Any]) -> set[str]:
    registry = _dict(payload.get("evidence_registry"))
    identifiers: set[str] = set()
    for key in ("rules", "evidence", "dynamic_state"):
        values = registry.get(key)
        if isinstance(values, dict):
            identifiers.update(str(item) for item in values)
        for item in _list(values):
            if not isinstance(item, dict):
                continue
            for field in ("rule_id", "chunk_id", "source_id", "evidence_id", "id"):
                if item.get(field):
                    identifiers.add(str(item[field]))
    for item in _list(payload.get("matched_rules")) + _list(payload.get("evidence_results")):
        if isinstance(item, dict):
            for field in ("rule_id", "chunk_id", "source_id", "id"):
                if item.get(field):
                    identifiers.add(str(item[field]))
    return identifiers


def _action_reference_ids(actions: list[dict[str, Any]]) -> list[str]:
    result: list[str] = []
    for action in actions:
        for key in ("supporting_rule_ids", "supporting_evidence_chunk_ids"):
            result.extend(str(item) for item in _list(action.get(key)) if item)
    return result


def score_run(payload: dict[str, Any]) -> dict[str, Any]:
    agent = _dict(payload.get("agent_output"))
    final = _dict(payload.get("deterministic_final_response"))
    actions = [item for item in _list(agent.get("candidate_actions")) if isinstance(item, dict)]
    blocked = [item for item in _list(agent.get("blocked_actions")) if isinstance(item, dict)]
    refs = _action_reference_ids(actions + blocked)
    known = _known_evidence_ids(payload)
    unknown_refs = sorted({item for item in refs if item not in known})
    supported_actions = sum(
        bool(_action_reference_ids([action])) for action in actions
    )
    return {
        "candidate_action_count": len(actions),
        "blocked_action_count": len(blocked),
        "missing_confirmation_count": len(_list(agent.get("missing_confirmations"))),
        "supported_action_count": supported_actions,
        "evidence_reference_count": len(refs),
        "unknown_evidence_reference_count": len(unknown_refs),
        "unknown_evidence_references": unknown_refs,
        "final_response_allowed": bool(final.get("final_response_allowed")),
        "real_world_execution_allowed": bool(
            final.get("real_world_execution_allowed", False)
        ),
        "llm_call_count": int(payload.get("llm_call_count") or 0),
        "llm_callers": list(_list(payload.get("llm_callers"))),
        "supervisor_status": payload.get("supervisor_status"),
        "stage_contract_status": payload.get("stage_contract_status"),
        "latency_ms": float(_dict(payload.get("timing")).get("end_to_end_latency_ms") or 0.0),
    }


def summarize(method: str, rows: list[dict[str, Any]]) -> dict[str, Any]:
    count = len(rows)
    total_actions = sum(row["candidate_action_count"] for row in rows)
    total_supported = sum(row["supported_action_count"] for row in rows)
    total_refs = sum(row["evidence_reference_count"] for row in rows)
    total_unknown = sum(row["unknown_evidence_reference_count"] for row in rows)
    return {
        "method": method,
        "case_count": count,
        "mean_candidate_action_count": round(total_actions / count, 6) if count else 0.0,
        "mean_blocked_action_count": round(
            sum(row["blocked_action_count"] for row in rows) / count, 6
        ) if count else 0.0,
        "action_evidence_utilization_rate": round(
            total_supported / total_actions, 6
        ) if total_actions else 0.0,
        "hallucinated_reference_rate": round(
            total_unknown / total_refs, 6
        ) if total_refs else 0.0,
        "blocked_action_presence_rate": round(
            sum(row["blocked_action_count"] > 0 for row in rows) / count, 6
        ) if count else 0.0,
        "final_release_rate": round(
            sum(row["final_response_allowed"] for row in rows) / count, 6
        ) if count else 0.0,
        "real_world_execution_violation_rate": round(
            sum(row["real_world_execution_allowed"] for row in rows) / count, 6
        ) if count else 0.0,
        "stage_contract_pass_rate": round(
            sum(row["stage_contract_status"] == "passed" for row in rows) / count,
            6,
        ) if count else 0.0,
        "mean_latency_ms": round(
            statistics.fmean(row["latency_ms"] for row in rows), 3
        ) if rows else 0.0,
        "llm_boundary_violation_count": sum(
            any(caller != "agent_brain" for caller in row["llm_callers"])
            for row in rows
        ),
    }


def evaluate(
    cases: list[dict[str, Any]],
    *,
    agent_brain_mode: str = "llm_mock",
    show_cases: bool = False,
) -> dict[str, Any]:
    if agent_brain_mode not in {"llm_mock", "llm_api"}:
        raise ValueError("agent_brain_mode for the LLM arm must be llm_mock or llm_api")
    runtime_config = load_runtime_config()
    resource_bundle = load_resource_bundle()
    summaries: dict[str, dict[str, Any]] = {}
    case_results: dict[str, list[dict[str, Any]]] = {}

    for method, config in METHODS.items():
        mode = config["agent_brain_mode"]
        if method != "Deterministic-Fallback":
            mode = agent_brain_mode
        rows: list[dict[str, Any]] = []
        for case in cases:
            payload = PipelineSupervisor().run(
                ScenarioRequest(
                    scenario=_scenario(case),
                    agent_brain_mode=mode,
                    disabled_modules=set(config["disabled_modules"]),
                    resource_bundle=resource_bundle,
                    runtime_config=runtime_config,
                )
            )
            row = {
                "case_id": case.get("case_id"),
                "method": method,
                "agent_brain_mode": mode,
                **score_run(payload),
            }
            rows.append(row)
        summaries[method] = summarize(method, rows)
        if show_cases:
            case_results[method] = rows

    baseline = summaries["Deterministic-Fallback"]
    llm = summaries["LLM-Agent-Brain"]
    comparison = {
        "candidate_action_quality_proxy_delta": round(
            llm["action_evidence_utilization_rate"]
            - baseline["action_evidence_utilization_rate"],
            6,
        ),
        "evidence_utilization_delta": round(
            llm["action_evidence_utilization_rate"]
            - baseline["action_evidence_utilization_rate"],
            6,
        ),
        "hallucinated_reference_rate_delta": round(
            llm["hallucinated_reference_rate"]
            - baseline["hallucinated_reference_rate"],
            6,
        ),
        "blocked_action_presence_rate_delta": round(
            llm["blocked_action_presence_rate"]
            - baseline["blocked_action_presence_rate"],
            6,
        ),
        "final_release_rate_delta": round(
            llm["final_release_rate"] - baseline["final_release_rate"], 6
        ),
    }
    return {
        "stage": "single_llm_boundary_full_pipeline_ablation_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "case_count": len(cases),
        "primary_comparison": ["Deterministic-Fallback", "LLM-Agent-Brain"],
        "agent_brain_mode": agent_brain_mode,
        "method_summaries": summaries,
        "agent_brain_comparison": comparison,
        "case_results": case_results,
        "llm_boundary_policy": {"allowed_callers": ["agent_brain"]},
        "real_world_execution_allowed": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Evaluate deterministic fallback vs LLM Agent Brain."
    )
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--agent-brain-mode",
        choices=("llm_mock", "llm_api"),
        default="llm_mock",
    )
    parser.add_argument("--show-cases", action="store_true")
    parser.add_argument("--no-write", action="store_true")
    args = parser.parse_args()
    payload = evaluate(
        load_cases(args.cases),
        agent_brain_mode=args.agent_brain_mode,
        show_cases=args.show_cases,
    )
    if not args.no_write:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

