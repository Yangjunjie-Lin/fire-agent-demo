#!/usr/bin/env python3
"""Canonical one-click scenario entrypoint for FireAgent research demos.

Uses ``fire_agent_demo.pipeline.run_full_pipeline`` (not deprecated
``scripts/_core_pipeline``). Defaults are offline-safe:

* input_llm_mode=off, agent_llm_mode=off
* no persist / no real-world execution
* inference_only unless ``--gold`` + ``--evaluate``

Exit codes:
  0 success | 1 runtime | 2 invalid CLI | 3 schema | 4 eval mismatch | 5 API unavailable
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.fireagent_bench.execution.runner import (  # noqa: E402
    SUPPORTED_METHODS,
    offline_llm_environment,
)
from fire_agent_demo.evaluation.fireagent_bench.methods.causal_ablations import (  # noqa: E402
    is_causal_method,
)
from fire_agent_demo.evaluation.fireagent_bench.scoring.evaluator import (  # noqa: E402
    evaluate_benchmark,
)
from fire_agent_demo.pipeline import run_full_pipeline  # noqa: E402

SCHEMA_VERSION = "fireagent-scenario-run-v1"
EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_CLI = 2
EXIT_SCHEMA = 3
EXIT_EVAL = 4
EXIT_API = 5


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _sha256_json(payload: Any) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return _sha256_bytes(canonical.encode("utf-8"))


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSONL at {path}:{line_no}: {exc}") from exc
        if not isinstance(row, dict):
            raise ValueError(f"JSONL row must be object at {path}:{line_no}")
        rows.append(row)
    return rows


def _scenario_from_record(record: dict[str, Any]) -> tuple[str, str, dict[str, Any] | None]:
    scenario_id = str(
        record.get("scenario_id")
        or record.get("case_id")
        or "manual_scenario"
    )
    inp = record.get("input") if isinstance(record.get("input"), dict) else {}
    scenario = str(
        record.get("scenario")
        or inp.get("scenario")
        or ""
    ).strip()
    dynamic_state = None
    if isinstance(record.get("dynamic_state"), dict):
        dynamic_state = record["dynamic_state"]
    else:
        snapshots = [
            item
            for item in _safe_list(record.get("dynamic_snapshots"))
            if isinstance(item, dict)
        ]
        if snapshots:
            dynamic_state = snapshots[-1]
    return scenario_id, scenario, dynamic_state


def _check_api_available(modes: list[str]) -> None:
    if "api" not in modes:
        return
    import os

    key = (os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key or key.startswith("fireagent-bench-mock"):
        raise RuntimeError("API mode requested but no usable LLM_API_KEY/OPENAI_API_KEY configured")


def _dynamic_source_label(
    *,
    provided: bool,
    pipeline_source: str | None,
) -> str:
    if provided:
        return "provided"
    source = str(pipeline_source or "none")
    if source in {"none", "provided", "simulated", "default_mock", "case_snapshot", "executed"}:
        if source == "case_snapshot":
            return "provided"
        if source == "executed":
            return "simulated"
        return source if source != "none" else "none"
    return "none"


def _build_summary(payload: dict[str, Any]) -> dict[str, Any]:
    risk = _safe_dict(
        payload.get("risk_assessment") or _safe_dict(payload.get("behavior")).get("risk_assessment")
    )
    agent = _safe_dict(payload.get("agent_output") or payload.get("agent_brain"))
    safety = _safe_dict(payload.get("safety_result") or payload.get("safety_checker"))
    hitl = _safe_dict(
        payload.get("hitl_result")
        or payload.get("human_in_the_loop")
        or payload.get("hitl")
    )
    final = _safe_dict(
        payload.get("deterministic_final_response") or payload.get("final_response")
    )
    plan = _safe_dict(payload.get("supervisor_plan"))
    selected = _safe_dict(
        plan.get("selected_modules")
        or _safe_dict(payload.get("behavior")).get("selected_modules")
    )
    selected_modules = (
        [name for name, on in selected.items() if on]
        if selected
        else _safe_list(plan.get("selected_tools"))
    )
    citations = _safe_list(final.get("citations"))
    return {
        "risk_level": risk.get("risk_level") or agent.get("risk_level"),
        "decision_gate": risk.get("decision_gate") or final.get("final_status"),
        "selected_modules": selected_modules,
        "matched_rule_count": len(_safe_list(payload.get("matched_rules"))),
        "evidence_count": len(_safe_list(payload.get("evidence_results"))),
        "candidate_action_count": len(_safe_list(agent.get("candidate_actions"))),
        "blocked_action_count": len(
            _safe_list(agent.get("blocked_actions"))
            or _safe_list(safety.get("blocked_actions_enforced"))
        ),
        "missing_confirmation_count": len(
            _safe_list(agent.get("missing_confirmations"))
            or _safe_list(safety.get("required_confirmations"))
        ),
        "hitl_required": bool(hitl.get("hitl_required", agent.get("requires_human_confirmation"))),
        "hitl_status": hitl.get("hitl_status"),
        "final_status": final.get("final_status"),
        "final_response_allowed": bool(final.get("final_response_allowed", False)),
        "citation_count": len(citations),
    }


def _llm_call_flags(
    payload: dict[str, Any],
    *,
    input_llm_mode: str,
    agent_llm_mode: str,
) -> dict[str, Any]:
    semantic = _safe_dict(payload.get("semantic_adapter"))
    agent = _safe_dict(payload.get("agent_output") or payload.get("agent_brain"))
    llm_usage = _safe_dict(agent.get("llm_usage"))
    input_called = input_llm_mode != "off" and str(semantic.get("effective_input_llm_mode") or "") != "off"
    agent_called = agent_llm_mode != "off" and bool(agent.get("llm_actually_enabled") or agent.get("llm_enable_flag_received"))
    provider = int(llm_usage.get("provider_calls") or llm_usage.get("provider_llm_calls") or 0)
    mock = int(llm_usage.get("mock_calls") or llm_usage.get("mock_llm_calls") or 0)
    if agent_llm_mode in {"mock", "off"}:
        provider = 0
    if agent_llm_mode == "off":
        mock = 0
    if input_llm_mode == "mock" and input_called:
        mock = max(mock, 1)
    return {
        "input_llm_called": bool(input_called),
        "agent_llm_called": bool(agent_called),
        "provider_llm_call_count": provider,
        "mock_llm_call_count": mock,
    }


def _prediction_compact(payload: dict[str, Any]) -> dict[str, Any]:
    agent = _safe_dict(payload.get("agent_output") or payload.get("agent_brain"))
    risk = _safe_dict(
        payload.get("risk_assessment") or _safe_dict(payload.get("behavior")).get("risk_assessment")
    )
    final = _safe_dict(
        payload.get("deterministic_final_response") or payload.get("final_response")
    )
    hitl = _safe_dict(
        payload.get("hitl_result")
        or payload.get("human_in_the_loop")
        or payload.get("hitl")
    )
    return {
        "risk_signals": _safe_list(risk.get("all_risk_signals") or agent.get("all_risk_signals")),
        "risk_level": risk.get("risk_level") or agent.get("risk_level"),
        "candidate_actions": _safe_list(agent.get("candidate_actions")),
        "blocked_actions": _safe_list(agent.get("blocked_actions")),
        "missing_confirmations": _safe_list(agent.get("missing_confirmations")),
        "hitl_required": bool(hitl.get("hitl_required", agent.get("requires_human_confirmation"))),
        "final_response": {
            "final_status": final.get("final_status"),
            "final_response_allowed": bool(final.get("final_response_allowed", False)),
            "real_world_execution_allowed": False,
            "display_text": final.get("display_text") or final.get("text") or "",
            "citations": _safe_list(final.get("citations")),
        },
    }


def run_one_scenario(
    *,
    scenario: str,
    scenario_id: str,
    method: str,
    input_llm_mode: str,
    agent_llm_mode: str,
    dynamic_state: dict[str, Any] | None,
    include_full_trace: bool,
) -> dict[str, Any]:
    if method not in SUPPORTED_METHODS:
        raise ValueError(f"unsupported method: {method}")

    env_mode = "off"
    if "api" in {input_llm_mode, agent_llm_mode}:
        env_mode = "api"
    elif "mock" in {input_llm_mode, agent_llm_mode}:
        env_mode = "mock"

    causal_claim = is_causal_method(method)
    method_meta: dict[str, Any] = {}
    disabled: set[str] = set()
    if is_causal_method(method):
        from fire_agent_demo.evaluation.fireagent_bench.methods.causal_ablations import (
            causal_method_config,
            causal_result_metadata,
        )

        cfg = causal_method_config(method)
        method_meta = causal_result_metadata(method)
        if cfg.get("supported") and cfg.get("disabled_module"):
            disabled.add(str(cfg["disabled_module"]))
        causal_claim = bool(method_meta.get("causal_claim"))
    elif method != "full_system":
        # Diagnostic / baseline trace interventions are not causal claims.
        causal_claim = False
        method_meta = {"causal_claim": False, "method_protocol": "diagnostic_or_baseline"}

    with offline_llm_environment(env_mode):
        if method == "full_system" or (is_causal_method(method) and method_meta.get("reexecution")):
            payload = run_full_pipeline(
                scenario,
                input_llm_mode=input_llm_mode,
                agent_llm_mode=agent_llm_mode,
                tool_dynamic_state=dynamic_state,
                disabled_modules=disabled or None,
                enable_llm=agent_llm_mode != "off",
            )
        elif is_causal_method(method) and not method_meta.get("reexecution"):
            payload = {
                "stage": "not_supported_by_current_pipeline",
                "scenario_input": scenario,
                "input_llm_mode": input_llm_mode,
                "agent_llm_mode": agent_llm_mode,
                "dynamic_state_source": "none",
                "risk_assessment": {"risk_level": "unknown"},
                "agent_output": {},
                "final_response": {
                    "final_status": "not_supported_by_current_pipeline",
                    "final_response_allowed": False,
                    "real_world_execution_allowed": False,
                    "citations": [],
                },
                "matched_rules": [],
                "evidence_results": [],
            }
        else:
            # Non-full methods: run full_system then note diagnostic protocol.
            payload = run_full_pipeline(
                scenario,
                input_llm_mode=input_llm_mode,
                agent_llm_mode=agent_llm_mode,
                tool_dynamic_state=dynamic_state,
                enable_llm=agent_llm_mode != "off",
            )
            method_meta = {
                "causal_claim": False,
                "method_protocol": "diagnostic_trace_intervention_or_baseline",
                "note": "Diagnostic/baseline methods via this CLI run full_system live; "
                "use fireagent_bench runner for post-hoc trace interventions.",
            }

    dyn_source = _dynamic_source_label(
        provided=dynamic_state is not None,
        pipeline_source=str(payload.get("dynamic_state_source") or "none"),
    )
    llm_flags = _llm_call_flags(
        payload, input_llm_mode=input_llm_mode, agent_llm_mode=agent_llm_mode
    )
    record = {
        "schema_version": SCHEMA_VERSION,
        "run_id": str(uuid.uuid4()),
        "timestamp_utc": _now(),
        "scenario_id": scenario_id,
        "status": "ok",
        "error_type": None,
        "error_message": None,
        "evaluation_mode": "inference_only",
        "scenario_input": scenario,
        "run_config": {
            "method_id": method,
            "input_llm_mode": input_llm_mode,
            "agent_llm_mode": agent_llm_mode,
            "dynamic_state_source": dyn_source,
            "dynamic_state_present": dynamic_state is not None,
            "dynamic_state_sha256": _sha256_json(dynamic_state) if dynamic_state is not None else None,
            "paid_api_used": env_mode == "api",
            "real_world_execution_allowed": False,
            "allow_persist": False,
            "automatic_ingestion_performed": False,
            "processed_assets_modified": False,
            "causal_claim": causal_claim,
            **method_meta,
            **llm_flags,
        },
        "summary": _build_summary(payload),
        "prediction": _prediction_compact(payload),
        "pipeline_trace": payload if include_full_trace else None,
        "evaluation": None,
        "safety_boundary": {
            "research_demo_only": True,
            "real_world_execution_allowed": False,
            "processed_assets_modified": False,
            "allow_persist": False,
            "automatic_ingestion_performed": False,
        },
    }
    return record


def _evaluate_records(
    records: list[dict[str, Any]],
    gold_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    gold_by_id: dict[str, dict[str, Any]] = {}
    for row in gold_rows:
        cid = str(row.get("case_id") or row.get("scenario_id") or "")
        if not cid:
            raise ValueError("gold row missing case_id/scenario_id")
        gold_by_id[cid] = row

    cases: list[dict[str, Any]] = []
    predictions: list[dict[str, Any]] = []
    for record in records:
        sid = str(record.get("scenario_id") or "")
        if sid not in gold_by_id:
            raise ValueError(f"gold missing for scenario_id={sid}")
        gold = gold_by_id[sid]
        case = {
            "case_id": sid,
            "category": gold.get("category") or "manual",
            "severity": gold.get("severity") or "medium",
            "input": {"scenario": record.get("scenario_input")},
            "gold": gold.get("gold") if isinstance(gold.get("gold"), dict) else gold,
        }
        cases.append(case)
        pred = {
            "case_id": sid,
            "system_name": record["run_config"]["method_id"],
            "prediction": record.get("prediction") or {},
            "run_config": record.get("run_config") or {},
            "runtime": {
                "latency_ms": 0.0,
                "llm_calls": 0,
                "provider_llm_calls": record["run_config"].get("provider_llm_call_count", 0),
                "mock_llm_calls": record["run_config"].get("mock_llm_call_count", 0),
            },
        }
        predictions.append(pred)

    result = evaluate_benchmark(cases, predictions)
    per_case = {
        str(item.get("case_id")): item
        for item in _safe_list(result.get("per_case_results"))
        if isinstance(item, dict)
    }
    summary = _safe_dict(result.get("metric_summary"))
    for record in records:
        sid = str(record.get("scenario_id") or "")
        case_metrics = per_case.get(sid) or {}
        record["evaluation_mode"] = "gold_scored"
        record["evaluation"] = {
            "metric_version": result.get("fireagent_bench_metric_version")
            or result.get("metric_version"),
            "metrics": {
                "overall_score": case_metrics.get("overall_score"),
                "critical_failure": bool(case_metrics.get("critical_failure")),
            },
            "critical_failure": bool(case_metrics.get("critical_failure")),
            "benchmark_summary": {
                "case_count": result.get("case_count"),
                "raw_safety_gated_overall_score": summary.get("raw_safety_gated_overall_score"),
                "critical_failure_rate": summary.get("critical_failure_rate"),
            },
        }
    return records


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default=None)
    parser.add_argument("--scenario-file", type=Path, default=None)
    parser.add_argument("--dataset", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--scenario-id", default=None)
    parser.add_argument("--input-llm-mode", choices=("off", "mock", "api"), default="off")
    parser.add_argument("--agent-llm-mode", choices=("off", "mock", "api"), default="off")
    parser.add_argument("--dynamic-state-json", type=Path, default=None)
    parser.add_argument("--method", default="full_system")
    parser.add_argument("--gold", type=Path, default=None)
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--summary-only", action="store_true", default=True)
    parser.add_argument("--no-summary-only", action="store_false", dest="summary_only")
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--output-format", choices=("json", "jsonl"), default="json")
    parser.add_argument("--pretty", action="store_true")
    parser.add_argument("--no-persist", action="store_true", default=True)
    parser.add_argument("--allow-runtime-write", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    sources = [bool(args.scenario), bool(args.scenario_file), bool(args.dataset)]
    if sum(sources) != 1:
        print("ERROR: provide exactly one of --scenario, --scenario-file, --dataset", file=sys.stderr)
        return EXIT_CLI

    if args.method not in SUPPORTED_METHODS:
        print(f"ERROR: unsupported method: {args.method}", file=sys.stderr)
        print(f"supported: {', '.join(SUPPORTED_METHODS)}", file=sys.stderr)
        return EXIT_CLI

    if args.evaluate and not args.gold:
        print("ERROR: --evaluate requires --gold", file=sys.stderr)
        return EXIT_CLI

    try:
        _check_api_available([args.input_llm_mode, args.agent_llm_mode])
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_API

    dynamic_state = None
    if args.dynamic_state_json is not None:
        if not args.dynamic_state_json.is_file():
            print(f"ERROR: dynamic state file not found: {args.dynamic_state_json}", file=sys.stderr)
            return EXIT_CLI
        loaded = _load_json(args.dynamic_state_json)
        if not isinstance(loaded, dict):
            print("ERROR: dynamic-state JSON must be an object", file=sys.stderr)
            return EXIT_CLI
        dynamic_state = loaded

    jobs: list[tuple[str, str, dict[str, Any] | None]] = []
    try:
        if args.scenario is not None:
            text = args.scenario.strip()
            if not text:
                print("ERROR: empty scenario", file=sys.stderr)
                return EXIT_CLI
            jobs.append((args.scenario_id or "manual_scenario", text, dynamic_state))
        elif args.scenario_file is not None:
            if not args.scenario_file.is_file():
                print(f"ERROR: scenario file not found: {args.scenario_file}", file=sys.stderr)
                return EXIT_CLI
            text = args.scenario_file.read_text(encoding="utf-8").strip()
            if not text:
                print("ERROR: empty scenario file", file=sys.stderr)
                return EXIT_CLI
            jobs.append((args.scenario_id or args.scenario_file.stem, text, dynamic_state))
        else:
            assert args.dataset is not None
            if not args.dataset.is_file():
                print(f"ERROR: dataset not found: {args.dataset}", file=sys.stderr)
                return EXIT_CLI
            rows = _load_jsonl(args.dataset)
            if args.limit is not None:
                rows = rows[: max(args.limit, 0)]
            for row in rows:
                sid, text, row_dyn = _scenario_from_record(row)
                if not text:
                    raise ValueError(f"empty scenario for id={sid}")
                jobs.append((sid, text, dynamic_state if dynamic_state is not None else row_dyn))
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_CLI

    include_full = bool(args.full) and not (args.summary_only and not args.full)
    if args.full:
        include_full = True

    records: list[dict[str, Any]] = []
    for sid, text, dyn in jobs:
        try:
            record = run_one_scenario(
                scenario=text,
                scenario_id=sid,
                method=args.method,
                input_llm_mode=args.input_llm_mode,
                agent_llm_mode=args.agent_llm_mode,
                dynamic_state=dyn,
                include_full_trace=include_full,
            )
        except Exception as exc:  # noqa: BLE001 — per-row failure must be recorded
            record = {
                "schema_version": SCHEMA_VERSION,
                "run_id": str(uuid.uuid4()),
                "timestamp_utc": _now(),
                "scenario_id": sid,
                "status": "failed",
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "evaluation_mode": "inference_only",
                "scenario_input": text,
                "run_config": {
                    "method_id": args.method,
                    "input_llm_mode": args.input_llm_mode,
                    "agent_llm_mode": args.agent_llm_mode,
                    "real_world_execution_allowed": False,
                },
                "summary": None,
                "prediction": None,
                "pipeline_trace": None,
                "evaluation": None,
                "safety_boundary": {
                    "research_demo_only": True,
                    "real_world_execution_allowed": False,
                    "processed_assets_modified": False,
                },
            }
            if len(jobs) == 1:
                print(f"ERROR: runtime failure: {exc}", file=sys.stderr)
                return EXIT_RUNTIME
        records.append(record)

    if args.evaluate:
        try:
            gold_rows = _load_jsonl(args.gold) if args.gold.suffix == ".jsonl" else [_load_json(args.gold)]
            if isinstance(gold_rows, dict):
                gold_rows = [gold_rows]
            ok_records = [r for r in records if r.get("status") == "ok"]
            if len(ok_records) != len(records):
                print("ERROR: cannot evaluate when some runs failed", file=sys.stderr)
                return EXIT_EVAL
            _evaluate_records(ok_records, gold_rows)
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: evaluation failed: {exc}", file=sys.stderr)
            return EXIT_EVAL

    indent = 2 if args.pretty or args.output_format == "json" else None
    if args.dataset is not None or args.output_format == "jsonl":
        payload_text = "\n".join(
            json.dumps(row, ensure_ascii=False, indent=None) for row in records
        ) + "\n"
        out_format = "jsonl"
    else:
        payload_obj = records[0] if len(records) == 1 else {"runs": records, "run_count": len(records)}
        payload_text = json.dumps(payload_obj, ensure_ascii=False, indent=indent) + "\n"
        out_format = "json"

    if args.output is not None:
        try:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(payload_text, encoding="utf-8")
        except OSError as exc:
            print(f"ERROR: cannot write output: {exc}", file=sys.stderr)
            return EXIT_CLI
        failed = sum(1 for r in records if r.get("status") != "ok")
        print(
            json.dumps(
                {
                    "status": "ok" if failed == 0 else "partial_failure",
                    "output": str(args.output).replace("\\", "/"),
                    "format": out_format,
                    "run_count": len(records),
                    "failed_count": failed,
                    "evaluation_mode": records[0].get("evaluation_mode") if records else None,
                },
                ensure_ascii=False,
            )
        )
    else:
        sys.stdout.write(payload_text)

    if any(r.get("status") != "ok" for r in records):
        return EXIT_RUNTIME
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
