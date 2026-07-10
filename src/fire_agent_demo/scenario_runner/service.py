"""Orchestration API for canonical scenario / dataset runs."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fire_agent_demo.evaluation.fireagent_bench.core.schema import SchemaValidationError
from fire_agent_demo.scenario_runner.evaluation import evaluate_canonical
from fire_agent_demo.scenario_runner.execution import SCENARIO_METHODS
from fire_agent_demo.scenario_runner.inputs import (
    InputError,
    check_api_available,
    load_cli_dynamic_state,
    prepare_inputs,
)
from fire_agent_demo.scenario_runner.outputs import (
    BATCH_SCHEMA_VERSION,
    SCHEMA_VERSION,
    build_failed_record,
    build_run_record,
    output_file_summary,
    serialize_output,
    write_output_file,
)

EXIT_OK = 0
EXIT_RUNTIME = 1
EXIT_CLI = 2
EXIT_SCHEMA = 3
EXIT_EVAL = 4
EXIT_API = 5

CLI_DESCRIPTION = """Canonical one-click scenario entrypoint for FireAgent research demos.

Supports only:
  - full_system
  - true causal re-execution methods (supported + reexecution)

Diagnostic baselines must use compare_methods.py / run_fireagent_bench.py.

Defaults: input/agent LLM off, no persist, inference_only unless --evaluate
on canonical cases (--dataset or --case-file).

Exit codes: 0 ok | 1 runtime | 2 CLI | 3 schema | 4 eval | 5 API unavailable
"""


@dataclass
class ScenarioRequestResult:
    record: dict[str, Any]
    benchmark_summary: dict[str, Any] | None = None


@dataclass
class DatasetRequestResult:
    records: list[dict[str, Any]]
    benchmark_summary: dict[str, Any] | None = None


def build_arg_parser(description: str | None = None) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description or CLI_DESCRIPTION)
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
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    return build_arg_parser().parse_args(argv)


def run_scenario_request(
    *,
    scenario: str,
    scenario_id: str,
    method: str = "full_system",
    input_llm_mode: str = "off",
    agent_llm_mode: str = "off",
    dynamic_state: dict[str, Any] | None = None,
    dynamic_source: str = "none",
    include_full_trace: bool = False,
    evaluate: bool = False,
    canonical_case: dict[str, Any] | None = None,
) -> ScenarioRequestResult:
    """Run a single scenario; optionally Gold-score against one canonical case."""
    record = build_run_record(
        scenario=scenario,
        scenario_id=scenario_id,
        method=method,
        input_llm_mode=input_llm_mode,
        agent_llm_mode=agent_llm_mode,
        dynamic_state=dynamic_state,
        dynamic_source=dynamic_source,
        include_full_trace=include_full_trace,
        gold_accessed=False,
    )
    benchmark_summary = None
    if evaluate:
        if canonical_case is None:
            raise ValueError("canonical cases required for evaluation")
        benchmark_summary = evaluate_canonical([record], [canonical_case])
    return ScenarioRequestResult(record=record, benchmark_summary=benchmark_summary)


def run_dataset_request(
    *,
    jobs: list[dict[str, Any]],
    method: str = "full_system",
    input_llm_mode: str = "off",
    agent_llm_mode: str = "off",
    include_full_trace: bool = False,
    evaluate: bool = False,
    canonical_cases: list[dict[str, Any]] | None = None,
) -> DatasetRequestResult:
    """Run dataset/case jobs; keep per-row failures when batch size > 1."""
    records: list[dict[str, Any]] = []
    for job in jobs:
        try:
            record = build_run_record(
                scenario=job["scenario"],
                scenario_id=job["scenario_id"],
                method=method,
                input_llm_mode=input_llm_mode,
                agent_llm_mode=agent_llm_mode,
                dynamic_state=job["dynamic_state"],
                dynamic_source=job["dynamic_source"],
                include_full_trace=include_full_trace,
                gold_accessed=False,
            )
        except SchemaValidationError:
            raise
        except Exception as exc:  # noqa: BLE001
            if len(jobs) == 1:
                raise
            record = build_failed_record(
                scenario=job["scenario"],
                scenario_id=job["scenario_id"],
                method=method,
                input_llm_mode=input_llm_mode,
                agent_llm_mode=agent_llm_mode,
                exc=exc,
            )
        records.append(record)

    benchmark_summary = None
    if evaluate:
        if not canonical_cases:
            raise ValueError("canonical cases required for evaluation")
        benchmark_summary = evaluate_canonical(records, canonical_cases)
    return DatasetRequestResult(records=records, benchmark_summary=benchmark_summary)


def run_cli(args: argparse.Namespace) -> int:
    """Full CLI orchestration: validate inputs, run, serialize, print/write, exit code."""
    if args.method not in SCENARIO_METHODS:
        print(
            "ERROR: This canonical scenario runner supports full_system and true causal "
            "re-execution methods only.\n"
            "Use scripts/evaluation/fireagent_bench/compare_methods.py for diagnostic baselines.",
            file=sys.stderr,
        )
        return EXIT_CLI

    try:
        check_api_available([args.input_llm_mode, args.agent_llm_mode])
    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_API

    try:
        cli_dyn = load_cli_dynamic_state(args.dynamic_state_json)
        prepared = prepare_inputs(
            scenario=args.scenario,
            scenario_file=args.scenario_file,
            dataset=args.dataset,
            case_file=args.case_file,
            scenario_id=args.scenario_id,
            limit=args.limit,
            evaluate=args.evaluate,
            cli_dynamic_state=cli_dyn,
        )
    except InputError as exc:
        print(f"ERROR: {exc.message}", file=sys.stderr)
        return exc.exit_code
    except SchemaValidationError as exc:
        print(f"ERROR: schema validation failed: {exc}", file=sys.stderr)
        return EXIT_SCHEMA
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_CLI

    include_full = bool(args.full)
    try:
        # Online execution only (evaluate separately to preserve exit codes).
        batch_result = run_dataset_request(
            jobs=prepared.jobs,
            method=args.method,
            input_llm_mode=args.input_llm_mode,
            agent_llm_mode=args.agent_llm_mode,
            include_full_trace=include_full,
            evaluate=False,
            canonical_cases=None,
        )
        records = batch_result.records
    except SchemaValidationError as exc:
        print(f"ERROR: schema validation failed: {exc}", file=sys.stderr)
        return EXIT_SCHEMA
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: runtime failure: {exc}", file=sys.stderr)
        return EXIT_RUNTIME

    benchmark_summary = None
    if args.evaluate:
        try:
            if not prepared.canonical_cases:
                raise ValueError("canonical cases required for evaluation")
            benchmark_summary = evaluate_canonical(records, prepared.canonical_cases)
        except Exception as exc:  # noqa: BLE001
            print(f"ERROR: evaluation failed: {exc}", file=sys.stderr)
            return EXIT_EVAL

    is_batch = len(records) > 1 or prepared.is_dataset
    try:
        payload_text = serialize_output(
            records=records,
            benchmark_summary=benchmark_summary,
            is_batch=is_batch,
            output_format=args.output_format,
            pretty=args.pretty,
        )
    except SchemaValidationError as exc:
        print(f"ERROR: schema validation failed: {exc}", file=sys.stderr)
        return EXIT_SCHEMA

    if args.output is not None:
        try:
            write_output_file(args.output, payload_text)
        except OSError as exc:
            print(f"ERROR: cannot write output: {exc}", file=sys.stderr)
            return EXIT_CLI
        print(
            json.dumps(
                output_file_summary(
                    output=args.output,
                    output_format=args.output_format,
                    records=records,
                ),
                ensure_ascii=False,
            )
        )
    else:
        sys.stdout.write(payload_text)

    if any(r.get("status") != "ok" for r in records):
        return EXIT_RUNTIME
    return EXIT_OK


__all__ = [
    "BATCH_SCHEMA_VERSION",
    "CLI_DESCRIPTION",
    "EXIT_API",
    "EXIT_CLI",
    "EXIT_EVAL",
    "EXIT_OK",
    "EXIT_RUNTIME",
    "EXIT_SCHEMA",
    "SCENARIO_METHODS",
    "SCHEMA_VERSION",
    "DatasetRequestResult",
    "ScenarioRequestResult",
    "build_arg_parser",
    "parse_args",
    "run_cli",
    "run_dataset_request",
    "run_scenario_request",
]
