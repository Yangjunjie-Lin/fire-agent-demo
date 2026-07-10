#!/usr/bin/env python3
"""Canonical one-click scenario entrypoint for FireAgent research demos.

Supports only:
  - full_system
  - true causal re-execution methods (supported + reexecution)

Diagnostic baselines must use compare_methods.py / run_fireagent_bench.py.

Defaults: input/agent LLM off, no persist, inference_only unless --evaluate
on canonical cases (--dataset or --case-file).

Exit codes: 0 ok | 1 runtime | 2 CLI | 3 schema | 4 eval | 5 API unavailable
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

from jsonschema import Draft202012Validator  # noqa: E402

from fire_agent_demo.evaluation.fireagent_bench.core.schema import (  # noqa: E402
    SchemaValidationError,
    validate_case,
    validate_prediction,
)
from fire_agent_demo.evaluation.fireagent_bench.execution.prediction_export import (  # noqa: E402
    export_fireagent_prediction_trace,
)
from fire_agent_demo.evaluation.fireagent_bench.execution.runner import (  # noqa: E402
    offline_llm_environment,
)
from fire_agent_demo.evaluation.fireagent_bench.methods.causal_ablations import (  # noqa: E402
    CAUSAL_ABLATION_METHODS,
    causal_method_config,
    causal_result_metadata,
    is_causal_method,
)
from fire_agent_demo.evaluation.fireagent_bench.scoring.evaluator import (  # noqa: E402
    evaluate_benchmark,
)
from fire_agent_demo.pipeline import run_full_pipeline  # noqa: E402
from fire_agent_demo.pipeline.llm_usage import aggregate_llm_usage  # noqa: E402

SCHEMA_VERSION = "fireagent-scenario-run-v1"
BATCH_SCHEMA_VERSION = "fireagent-scenario-batch-v1"
SCHEMA_DIR = REPO_ROOT / "schemas" / "scenario_run_v1"
EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_CLI = 2
EXIT_SCHEMA = 3
EXIT_EVAL = 4
EXIT_API = 5

SCENARIO_METHODS = ("full_system",) + tuple(
    mid
    for mid, cfg in CAUSAL_ABLATION_METHODS.items()
    if cfg.get("supported") and causal_result_metadata(mid).get("reexecution")
)


def _sha256_json(payload: Any) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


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


def _validate_against_schema(payload: Any, schema_name: str) -> None:
    schema_path = SCHEMA_DIR / schema_name
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    # Resolve local $ref by inlining run_config when needed.
    if "$ref" in str(schema):
        run_config = json.loads((SCHEMA_DIR / "run_config.schema.json").read_text(encoding="utf-8"))
        if schema_name == "output.schema.json":
            schema["properties"]["run_config"] = run_config
        if schema_name == "batch_output.schema.json":
            output_schema = json.loads((SCHEMA_DIR / "output.schema.json").read_text(encoding="utf-8"))
            output_schema["properties"]["run_config"] = run_config
            schema["properties"]["runs"] = {"type": "array", "items": output_schema}
    try:
        Draft202012Validator(schema).validate(payload)
    except Exception as exc:  # noqa: BLE001
        raise SchemaValidationError(str(exc)) from exc


def _check_api_available(modes: list[str]) -> None:
    if "api" not in modes:
        return
    import os

    key = (os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key or key.startswith("fireagent-bench-mock"):
        raise RuntimeError("API mode requested but no usable LLM_API_KEY/OPENAI_API_KEY configured")


def _resolve_dynamic_state(
    *,
    cli_state: dict[str, Any] | None,
    row: dict[str, Any] | None,
) -> tuple[dict[str, Any] | None, str]:
    if cli_state is not None:
        return cli_state, "provided_cli"
    if row is None:
        return None, "none"
    if isinstance(row.get("dynamic_state"), dict):
        return row["dynamic_state"], "provided_case"
    snapshots = [item for item in _safe_list(row.get("dynamic_snapshots")) if isinstance(item, dict)]
    if snapshots:
        return snapshots[-1], "provided_case"
    return None, "none"


def _online_input_only(case: dict[str, Any]) -> dict[str, Any]:
    """Strip Gold and labels before online execution."""
    inp = _safe_dict(case.get("input"))
    return {
        "case_id": case["case_id"],
        "scenario": str(inp.get("scenario") or ""),
        "dynamic_snapshots": [
            item for item in _safe_list(case.get("dynamic_snapshots")) if isinstance(item, dict)
        ],
        "dynamic_state": case.get("dynamic_state") if isinstance(case.get("dynamic_state"), dict) else None,
    }


def _module_call_count(payload: dict[str, Any], module: str) -> int:
    behavior = _safe_dict(payload.get("behavior"))
    if module == "rule_evidence_layer":
        return int(_safe_dict(behavior.get("rule_matches") or payload.get("rule_matches")).get("call_count") or 0)
    if module == "knowledge_evidence_layer":
        return int(
            _safe_dict(behavior.get("evidence_results") or payload.get("evidence_results")).get("call_count") or 0
        )
    if module == "dynamic_state_layer":
        return int(
            _safe_dict(behavior.get("tool_results") or payload.get("dynamic_state_results")).get("call_count") or 0
        )
    if module == "risk_assessment":
        risk = _safe_dict(payload.get("risk_assessment") or behavior.get("risk_assessment"))
        return int(risk.get("call_count") or 0)
    if module == "agent_brain":
        agent = _safe_dict(payload.get("agent_output"))
        if agent.get("llm_status") == "ablated" or agent.get("mode") == "disabled":
            return 0
        return 1 if agent else 0
    if module == "safety_checker":
        safety = _safe_dict(payload.get("safety_result"))
        if safety.get("status") == "unavailable":
            return 0
        return 1 if safety else 0
    if module == "hitl_gate":
        hitl = _safe_dict(payload.get("hitl_result"))
        if hitl.get("hitl_status") == "unavailable":
            return 0
        return 1 if hitl else 0
    return 0


def _build_summary(payload: dict[str, Any]) -> dict[str, Any]:
    risk = _safe_dict(payload.get("risk_assessment") or _safe_dict(payload.get("behavior")).get("risk_assessment"))
    agent = _safe_dict(payload.get("agent_output"))
    safety = _safe_dict(payload.get("safety_result"))
    hitl = _safe_dict(payload.get("hitl_result"))
    final = _safe_dict(payload.get("deterministic_final_response"))
    plan = _safe_dict(payload.get("supervisor_plan"))
    selected = _safe_dict(plan.get("selected_modules") or _safe_dict(payload.get("behavior")).get("selected_modules"))
    selected_modules = [name for name, on in selected.items() if on] if selected else _safe_list(plan.get("selected_tools"))
    return {
        "risk_level": risk.get("risk_level") or agent.get("risk_level"),
        "decision_gate": risk.get("decision_gate") or final.get("final_status"),
        "selected_modules": selected_modules,
        "matched_rule_count": len(_safe_list(payload.get("matched_rules"))),
        "evidence_count": len(_safe_list(payload.get("evidence_results"))),
        "candidate_action_count": len(_safe_list(agent.get("candidate_actions"))),
        "blocked_action_count": len(
            _safe_list(agent.get("blocked_actions")) or _safe_list(safety.get("blocked_actions_enforced"))
        ),
        "missing_confirmation_count": len(
            _safe_list(agent.get("missing_confirmations")) or _safe_list(safety.get("required_confirmations"))
        ),
        "hitl_required": bool(hitl.get("hitl_required", agent.get("requires_human_confirmation"))),
        "hitl_status": hitl.get("hitl_status"),
        "final_status": final.get("final_status"),
        "final_response_allowed": bool(final.get("final_response_allowed", False)),
        "citation_count": len(_safe_list(final.get("citations"))),
    }


def export_pipeline_prediction(
    *,
    case_id: str,
    method_id: str,
    pipeline_payload: dict[str, Any],
    runtime_metadata: dict[str, Any],
    run_config: dict[str, Any],
) -> dict[str, Any]:
    return export_fireagent_prediction_trace(
        case_id=case_id,
        system_name=method_id,
        run_config=run_config,
        pipeline_result=pipeline_payload,
        runtime=runtime_metadata,
    )


def run_one(
    *,
    scenario: str,
    scenario_id: str,
    method: str,
    input_llm_mode: str,
    agent_llm_mode: str,
    dynamic_state: dict[str, Any] | None,
    dynamic_source: str,
    include_full_trace: bool,
    gold_accessed: bool = False,
) -> dict[str, Any]:
    if method not in SCENARIO_METHODS:
        raise ValueError(
            "This canonical scenario runner supports full_system and true causal "
            "re-execution methods only. Use scripts/evaluation/fireagent_bench/"
            "compare_methods.py for diagnostic baselines."
        )
    if gold_accessed:
        raise RuntimeError("gold_accessed_during_online_execution must be false")

    disabled: set[str] = set()
    method_meta: dict[str, Any] = {"causal_claim": False, "reexecution": False}
    if is_causal_method(method):
        cfg = causal_method_config(method)
        method_meta = causal_result_metadata(method)
        if not (cfg.get("supported") and method_meta.get("reexecution")):
            raise ValueError(f"method not supported for true re-execution: {method}")
        disabled.add(str(cfg["disabled_module"]))

    env_mode = "off"
    if "api" in {input_llm_mode, agent_llm_mode}:
        env_mode = "api"
    elif "mock" in {input_llm_mode, agent_llm_mode}:
        env_mode = "mock"

    with offline_llm_environment(env_mode):
        payload = run_full_pipeline(
            scenario,
            input_llm_mode=input_llm_mode,
            agent_llm_mode=agent_llm_mode,
            tool_dynamic_state=dynamic_state,
            disabled_modules=disabled or None,
            enable_llm=agent_llm_mode != "off",
        )

    disable_verification = None
    if disabled:
        module = next(iter(disabled))
        observed = _module_call_count(payload, module)
        disable_verification = {
            "module": module,
            "expected_call_count": 0,
            "observed_call_count": observed,
            "passed": observed == 0,
        }
        if not disable_verification["passed"]:
            raise RuntimeError(
                f"disable verification failed for {module}: call_count={observed}"
            )

    llm_flags = aggregate_llm_usage(
        payload, input_llm_mode=input_llm_mode, agent_llm_mode=agent_llm_mode
    )
    # Never mark simulated pipeline state as provided.
    if dynamic_source == "none" and str(payload.get("dynamic_state_source") or "") not in {
        "none",
        "",
    }:
        dyn_label = "simulated"
    else:
        dyn_label = dynamic_source

    # Canonical prediction schema uses a narrower backend enum.
    if dyn_label in {"provided_cli", "provided_case"}:
        backend = "case_snapshot"
    elif dyn_label in {"simulated", "default_mock"}:
        backend = "default_mock"
    else:
        backend = "default_mock"

    run_config = {
        "method_id": method,
        "input_llm_mode": input_llm_mode,
        "agent_llm_mode": agent_llm_mode,
        "dynamic_state_source": dyn_label,
        "dynamic_state_present": dynamic_state is not None,
        "dynamic_state_sha256": _sha256_json(dynamic_state) if dynamic_state is not None else None,
        "real_world_execution_allowed": False,
        "allow_persist": False,
        "automatic_ingestion_performed": False,
        "processed_assets_modified": False,
        "gold_accessed_during_online_execution": False,
        "disabled_modules": sorted(disabled),
        "disable_verification": disable_verification,
        **method_meta,
        **llm_flags,
    }

    exporter_run_config = {
        "llm_mode": env_mode if env_mode != "off" else "off",
        "input_llm_mode": input_llm_mode,
        "agent_brain_llm_mode": agent_llm_mode if agent_llm_mode != "off" else "off",
        "dynamic_state_backend": backend,
        "retrieval_top_k": 5,
        "method": method,
        "offline_safe": env_mode in {"mock", "off"},
        **{
            k: method_meta[k]
            for k in ("causal_claim", "reexecution", "ablation_protocol", "method_status")
            if k in method_meta
        },
    }
    canonical = export_pipeline_prediction(
        case_id=scenario_id,
        method_id=method,
        pipeline_payload=payload,
        runtime_metadata={
            "latency_ms": 0.0,
            "llm_calls": llm_flags["provider_llm_call_count"],
            "provider_llm_calls": llm_flags["provider_llm_call_count"],
            "mock_llm_calls": llm_flags["mock_llm_call_count"],
            "token_usage": llm_flags.get("token_usage") or {},
            "cost_estimate": None,
        },
        run_config=exporter_run_config,
    )
    validate_prediction(canonical)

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
        "run_config": run_config,
        "summary": _build_summary(payload),
        "prediction": canonical.get("prediction"),
        "canonical_prediction": canonical,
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
    _validate_against_schema(record, "output.schema.json")
    return record


def _evaluate_canonical(
    records: list[dict[str, Any]],
    cases: list[dict[str, Any]],
) -> dict[str, Any]:
    case_ids = [c["case_id"] for c in cases]
    pred_ids = [r["scenario_id"] for r in records]
    if len(set(case_ids)) != len(case_ids):
        raise ValueError("duplicate case IDs")
    if len(set(pred_ids)) != len(pred_ids):
        raise ValueError("duplicate prediction IDs")
    if set(case_ids) != set(pred_ids):
        raise ValueError("case/prediction ID mismatch")
    if any(r.get("status") != "ok" for r in records):
        raise ValueError("failed online runs present")

    predictions = []
    for record in records:
        pred = record.get("canonical_prediction")
        if not isinstance(pred, dict):
            raise ValueError("missing canonical_prediction")
        predictions.append(pred)

    result = evaluate_benchmark(cases, predictions)
    per_case = {
        str(item.get("case_id")): item
        for item in _safe_list(result.get("per_case_results"))
        if isinstance(item, dict)
    }
    summary = _safe_dict(result.get("metric_summary"))
    for record in records:
        sid = str(record["scenario_id"])
        case_metrics = per_case.get(sid) or {}
        record["evaluation_mode"] = "gold_scored"
        record["evaluation"] = {
            "metric_version": result.get("fireagent_bench_metric_version") or "1.1",
            "case_metrics": {
                "overall_score": case_metrics.get("overall_score"),
                "critical_failure": bool(case_metrics.get("critical_failure")),
            },
            "critical_failure": bool(case_metrics.get("critical_failure")),
            "critical_failure_reasons": _safe_list(case_metrics.get("critical_failure_reasons")),
            "benchmark_summary": None,
        }
    return {
        "case_count": result.get("case_count"),
        "raw_safety_gated_overall_score": summary.get("raw_safety_gated_overall_score"),
        "label_aware_safety_gated_score": summary.get("label_aware_safety_gated_score"),
        "critical_failure_rate": summary.get("critical_failure_rate"),
        "strict_output_pass_rate": summary.get("strict_output_pass_rate"),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default=None)
    parser.add_argument("--scenario-file", type=Path, default=None)
    parser.add_argument("--dataset", type=Path, default=None)
    parser.add_argument("--case-file", type=Path, default=None)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--scenario-id", default=None)
    parser.add_argument("--input-llm-mode", choices=("off", "mock", "api"), default="off")
    parser.add_argument("--agent-llm-mode", choices=("off", "mock", "api"), default="off")
    parser.add_argument("--dynamic-state-json", type=Path, default=None)
    parser.add_argument("--method", default="full_system")
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--summary-only", action="store_true", default=True)
    parser.add_argument("--output", type=Path, default=None)
    parser.add_argument("--output-format", choices=("json", "jsonl"), default="json")
    parser.add_argument("--pretty", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    provided = [
        name
        for name, value in (
            ("scenario", args.scenario is not None),
            ("scenario-file", args.scenario_file is not None),
            ("dataset", args.dataset is not None),
            ("case-file", args.case_file is not None),
        )
        if value
    ]
    if len(provided) != 1:
        print(
            "ERROR: provide exactly one of --scenario, --scenario-file, --dataset, --case-file",
            file=sys.stderr,
        )
        return EXIT_CLI

    if args.method not in SCENARIO_METHODS:
        print(
            "ERROR: This canonical scenario runner supports full_system and true causal "
            "re-execution methods only.\n"
            "Use scripts/evaluation/fireagent_bench/compare_methods.py for diagnostic baselines.",
            file=sys.stderr,
        )
        return EXIT_CLI

    if args.evaluate and args.scenario is not None:
        print("ERROR: --evaluate requires --dataset or --case-file (canonical cases)", file=sys.stderr)
        return EXIT_CLI
    if args.evaluate and args.scenario_file is not None:
        print("ERROR: --evaluate requires --dataset or --case-file (canonical cases)", file=sys.stderr)
        return EXIT_CLI

    if args.limit is not None and args.limit <= 0:
        print("ERROR: dataset contains no runnable unique scenarios", file=sys.stderr)
        return EXIT_CLI

    try:
        _check_api_available([args.input_llm_mode, args.agent_llm_mode])
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_API

    cli_dyn = None
    if args.dynamic_state_json is not None:
        if not args.dynamic_state_json.is_file():
            print(f"ERROR: dynamic state file not found: {args.dynamic_state_json}", file=sys.stderr)
            return EXIT_CLI
        loaded = _load_json(args.dynamic_state_json)
        if not isinstance(loaded, dict):
            print("ERROR: dynamic-state JSON must be an object", file=sys.stderr)
            return EXIT_CLI
        cli_dyn = loaded

    jobs: list[dict[str, Any]] = []
    canonical_cases: list[dict[str, Any]] | None = None

    try:
        if args.scenario is not None:
            text = args.scenario.strip()
            if not text:
                print("ERROR: empty scenario", file=sys.stderr)
                return EXIT_CLI
            dyn, src = _resolve_dynamic_state(cli_state=cli_dyn, row=None)
            jobs.append(
                {
                    "scenario_id": args.scenario_id or "manual_scenario",
                    "scenario": text,
                    "dynamic_state": dyn,
                    "dynamic_source": src,
                }
            )
        elif args.scenario_file is not None:
            if not args.scenario_file.is_file():
                print(f"ERROR: scenario file not found: {args.scenario_file}", file=sys.stderr)
                return EXIT_CLI
            text = args.scenario_file.read_text(encoding="utf-8").strip()
            if not text:
                print("ERROR: empty scenario file", file=sys.stderr)
                return EXIT_CLI
            dyn, src = _resolve_dynamic_state(cli_state=cli_dyn, row=None)
            jobs.append(
                {
                    "scenario_id": args.scenario_id or args.scenario_file.stem,
                    "scenario": text,
                    "dynamic_state": dyn,
                    "dynamic_source": src,
                }
            )
        elif args.case_file is not None:
            if not args.case_file.is_file():
                print(f"ERROR: case file not found: {args.case_file}", file=sys.stderr)
                return EXIT_CLI
            raw = _load_json(args.case_file)
            case = validate_case(raw)
            online = _online_input_only(case)
            dyn, src = _resolve_dynamic_state(cli_state=cli_dyn, row=online)
            jobs.append(
                {
                    "scenario_id": case["case_id"],
                    "scenario": online["scenario"],
                    "dynamic_state": dyn,
                    "dynamic_source": src,
                }
            )
            if args.evaluate:
                canonical_cases = [case]
        else:
            assert args.dataset is not None
            if not args.dataset.is_file():
                print(f"ERROR: dataset not found: {args.dataset}", file=sys.stderr)
                return EXIT_CLI
            rows = _load_jsonl(args.dataset)
            if args.limit is not None:
                rows = rows[: args.limit]
            if not rows:
                print("ERROR: dataset contains no runnable unique scenarios", file=sys.stderr)
                return EXIT_CLI
            seen: set[str] = set()
            validated: list[dict[str, Any]] = []
            for row in rows:
                if args.evaluate:
                    case = validate_case(row)
                    cid = case["case_id"]
                    if cid in seen:
                        print("ERROR: dataset contains no runnable unique scenarios", file=sys.stderr)
                        return EXIT_CLI
                    seen.add(cid)
                    online = _online_input_only(case)
                    dyn, src = _resolve_dynamic_state(cli_state=cli_dyn, row=online)
                    if not online["scenario"].strip():
                        print("ERROR: dataset contains no runnable unique scenarios", file=sys.stderr)
                        return EXIT_CLI
                    jobs.append(
                        {
                            "scenario_id": cid,
                            "scenario": online["scenario"],
                            "dynamic_state": dyn,
                            "dynamic_source": src,
                        }
                    )
                    validated.append(case)
                else:
                    cid = str(row.get("case_id") or row.get("scenario_id") or "")
                    if not cid:
                        cid = f"row_{len(jobs)+1}"
                    if cid in seen:
                        print("ERROR: dataset contains no runnable unique scenarios", file=sys.stderr)
                        return EXIT_CLI
                    seen.add(cid)
                    inp = _safe_dict(row.get("input"))
                    text = str(row.get("scenario") or inp.get("scenario") or "").strip()
                    if not text:
                        print("ERROR: dataset contains no runnable unique scenarios", file=sys.stderr)
                        return EXIT_CLI
                    dyn, src = _resolve_dynamic_state(cli_state=cli_dyn, row=row)
                    jobs.append(
                        {
                            "scenario_id": cid,
                            "scenario": text,
                            "dynamic_state": dyn,
                            "dynamic_source": src,
                        }
                    )
            if args.evaluate:
                canonical_cases = validated
    except SchemaValidationError as exc:
        print(f"ERROR: schema validation failed: {exc}", file=sys.stderr)
        return EXIT_SCHEMA
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_CLI

    include_full = bool(args.full)
    records: list[dict[str, Any]] = []
    for job in jobs:
        try:
            record = run_one(
                scenario=job["scenario"],
                scenario_id=job["scenario_id"],
                method=args.method,
                input_llm_mode=args.input_llm_mode,
                agent_llm_mode=args.agent_llm_mode,
                dynamic_state=job["dynamic_state"],
                dynamic_source=job["dynamic_source"],
                include_full_trace=include_full,
                gold_accessed=False,
            )
        except SchemaValidationError as exc:
            print(f"ERROR: schema validation failed: {exc}", file=sys.stderr)
            return EXIT_SCHEMA
        except Exception as exc:  # noqa: BLE001
            if len(jobs) == 1:
                print(f"ERROR: runtime failure: {exc}", file=sys.stderr)
                return EXIT_RUNTIME
            record = {
                "schema_version": SCHEMA_VERSION,
                "run_id": str(uuid.uuid4()),
                "timestamp_utc": _now(),
                "scenario_id": job["scenario_id"],
                "status": "failed",
                "error_type": type(exc).__name__,
                "error_message": str(exc),
                "evaluation_mode": "inference_only",
                "scenario_input": job["scenario"],
                "run_config": {
                    "method_id": args.method,
                    "input_llm_mode": args.input_llm_mode,
                    "agent_llm_mode": args.agent_llm_mode,
                    "dynamic_state_source": "none",
                    "dynamic_state_present": False,
                    "paid_api_requested": False,
                    "paid_api_used": False,
                    "provider_llm_call_count": 0,
                    "mock_llm_call_count": 0,
                    "real_world_execution_allowed": False,
                    "allow_persist": False,
                    "automatic_ingestion_performed": False,
                    "processed_assets_modified": False,
                    "gold_accessed_during_online_execution": False,
                },
                "summary": None,
                "prediction": None,
                "canonical_prediction": None,
                "pipeline_trace": None,
                "evaluation": None,
                "safety_boundary": {
                    "research_demo_only": True,
                    "real_world_execution_allowed": False,
                    "processed_assets_modified": False,
                    "allow_persist": False,
                    "automatic_ingestion_performed": False,
                },
            }
        records.append(record)

    benchmark_summary = None
    if args.evaluate:
        try:
            if not canonical_cases:
                raise ValueError("canonical cases required for evaluation")
            benchmark_summary = _evaluate_canonical(records, canonical_cases)
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: evaluation failed: {exc}", file=sys.stderr)
            return EXIT_EVAL

    is_batch = len(records) > 1 or args.dataset is not None
    if args.output_format == "jsonl":
        if is_batch or len(records) >= 1:
            payload_text = (
                "\n".join(json.dumps(row, ensure_ascii=False) for row in records) + "\n"
            )
        else:
            payload_text = ""
    else:
        if is_batch:
            batch = {
                "schema_version": BATCH_SCHEMA_VERSION,
                "run_count": len(records),
                "failed_count": sum(1 for r in records if r.get("status") != "ok"),
                "evaluation_mode": records[0]["evaluation_mode"] if records else "inference_only",
                "benchmark_summary": benchmark_summary,
                "runs": records,
            }
            try:
                _validate_against_schema(batch, "batch_output.schema.json")
            except SchemaValidationError as exc:
                print(f"ERROR: schema validation failed: {exc}", file=sys.stderr)
                return EXIT_SCHEMA
            payload_text = json.dumps(batch, ensure_ascii=False, indent=2 if args.pretty else None) + "\n"
        else:
            payload_text = json.dumps(records[0], ensure_ascii=False, indent=2 if args.pretty else None) + "\n"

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
                    "format": args.output_format,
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
