"""Orchestration API for canonical scenario / dataset runs."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fire_agent_demo.control_planes.evaluation.fireagent_bench.core.schema import (
    SchemaValidationError,
)
from fire_agent_demo.shared.paths import PROJECT_ROOT
from fire_agent_demo.runtime.stages.context.vision.errors import VisionError
from fire_agent_demo.control_planes.scenario_runner.evaluation import evaluate_canonical
from fire_agent_demo.control_planes.scenario_runner.execution import SCENARIO_METHODS
from fire_agent_demo.control_planes.scenario_runner.inputs import (
    InputError,
    load_cli_dynamic_state,
    prepare_inputs,
)
from fire_agent_demo.control_planes.scenario_runner.outputs import (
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

DEFAULT_RESOURCE_CONFIG = PROJECT_ROOT / "configs" / "resources" / "default_v1.yaml"
DEFAULT_RUNTIME_CONFIG = PROJECT_ROOT / "configs" / "runtime" / "default_v1.yaml"

CLI_DESCRIPTION = """Canonical one-click scenario entrypoint for FireAgent research demos.

Supports only:
  - full_system
  - true causal re-execution methods (supported + reexecution)

Diagnostic baselines must use compare_methods.py / run_fireagent_bench.py.

Defaults: deterministic Agent Brain, no persist, inference_only unless --evaluate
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
    parser.add_argument(
        "--agent-brain-mode",
        choices=("deterministic", "llm_mock", "llm_api"),
        default=None,
        help="Per-run override; otherwise runtime default_mode, then deterministic.",
    )
    parser.add_argument(
        "--output-language",
        choices=("zh-CN", "en"),
        default="zh-CN",
    )
    parser.add_argument("--dynamic-state-json", type=Path, default=None)
    parser.add_argument(
        "--image",
        type=Path,
        default=None,
        help="Optional local image for research-only observation",
    )
    parser.add_argument(
        "--vision-config",
        type=Path,
        default=None,
        help="Versioned visual provider YAML",
    )
    parser.add_argument(
        "--resource-config",
        type=Path,
        default=DEFAULT_RESOURCE_CONFIG,
        help="Resource bundle YAML (default: configs/resources/default_v1.yaml)",
    )
    parser.add_argument(
        "--runtime-config",
        type=Path,
        default=DEFAULT_RUNTIME_CONFIG,
        help="Runtime config YAML (default: configs/runtime/default_v1.yaml)",
    )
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


def _load_online_configs(
    *,
    resource_config: Path | None,
    runtime_config: Path | None,
) -> tuple[Any, Any]:
    """Load resource bundle + runtime config once per request (not per case)."""
    from fire_agent_demo.shared.config import load_runtime_config
    from fire_agent_demo.shared.resources import load_resource_bundle

    bundle = load_resource_bundle(resource_config or DEFAULT_RESOURCE_CONFIG)
    runtime = load_runtime_config(runtime_config or DEFAULT_RUNTIME_CONFIG)
    return bundle, runtime


def run_scenario_request(
    *,
    scenario: str,
    scenario_id: str,
    method: str = "full_system",
    agent_brain_mode: str | None = None,
    dynamic_state: dict[str, Any] | None = None,
    dynamic_source: str = "none",
    include_full_trace: bool = False,
    evaluate: bool = False,
    canonical_case: dict[str, Any] | None = None,
    resource_config: Path | None = None,
    runtime_config: Path | None = None,
    resource_bundle: Any = None,
    runtime_config_obj: Any = None,
    output_language: str = "zh-CN",
    media: list[dict[str, Any]] | None = None,
    vision_config: Path | str | dict[str, Any] | None = None,
) -> ScenarioRequestResult:
    """Run a single scenario; optionally Gold-score against one canonical case."""
    if resource_bundle is None or runtime_config_obj is None:
        loaded_bundle, loaded_runtime = _load_online_configs(
            resource_config=resource_config,
            runtime_config=runtime_config,
        )
        if resource_bundle is None:
            resource_bundle = loaded_bundle
        if runtime_config_obj is None:
            runtime_config_obj = loaded_runtime
    record = build_run_record(
        scenario=scenario,
        scenario_id=scenario_id,
        method=method,
        agent_brain_mode=agent_brain_mode,
        dynamic_state=dynamic_state,
        dynamic_source=dynamic_source,
        include_full_trace=include_full_trace,
        gold_accessed=False,
        resource_bundle=resource_bundle,
        runtime_config=runtime_config_obj,
        output_language=output_language,
        media=media,
        vision_config=vision_config,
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
    agent_brain_mode: str | None = None,
    include_full_trace: bool = False,
    evaluate: bool = False,
    canonical_cases: list[dict[str, Any]] | None = None,
    resource_config: Path | None = None,
    runtime_config: Path | None = None,
    resource_bundle: Any = None,
    runtime_config_obj: Any = None,
    output_language: str = "zh-CN",
    media: list[dict[str, Any]] | None = None,
    vision_config: Path | str | dict[str, Any] | None = None,
) -> DatasetRequestResult:
    """Run dataset/case jobs; keep per-row failures when batch size > 1."""
    if resource_bundle is None or runtime_config_obj is None:
        loaded_bundle, loaded_runtime = _load_online_configs(
            resource_config=resource_config,
            runtime_config=runtime_config,
        )
        if resource_bundle is None:
            resource_bundle = loaded_bundle
        if runtime_config_obj is None:
            runtime_config_obj = loaded_runtime
    records: list[dict[str, Any]] = []
    for job in jobs:
        try:
            record = build_run_record(
                scenario=job["scenario"],
                scenario_id=job["scenario_id"],
                method=method,
                agent_brain_mode=agent_brain_mode,
                dynamic_state=job["dynamic_state"],
                dynamic_source=job["dynamic_source"],
                include_full_trace=include_full_trace,
                gold_accessed=False,
                resource_bundle=resource_bundle,
                runtime_config=runtime_config_obj,
                output_language=output_language,
                media=(
                    media
                    if media is not None
                    else (
                        job.get("media") if isinstance(job.get("media"), list) else None
                    )
                ),
                vision_config=vision_config,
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
                agent_brain_mode=agent_brain_mode,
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
        resource_bundle, runtime_config_obj = _load_online_configs(
            resource_config=args.resource_config,
            runtime_config=args.runtime_config,
        )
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
            resource_bundle=resource_bundle,
        )
        if args.image is not None and prepared.is_dataset:
            raise InputError(
                "--image is supported for a single scenario/case only", exit_code=2
            )
        if args.image is not None:
            from fire_agent_demo.runtime.stages.context.vision.provider import (
                load_vision_provider_config,
            )
            from fire_agent_demo.runtime.stages.context.vision.validation import (
                load_image_input,
            )

            vision_config = load_vision_provider_config(args.vision_config)
            load_image_input(
                {
                    "media_id": "cli_image_001",
                    "media_type": "image",
                    "source_type": "local_path",
                    "path": str(args.image),
                },
                config=vision_config,
                project_root=PROJECT_ROOT,
            )
            if vision_config.enabled and vision_config.backend == "ultralytics_yolo":
                from fire_agent_demo.runtime.stages.context.vision.ultralytics_adapter import (
                    ProcessIsolatedUltralyticsAdapter,
                )

                # Validate local-only path and digest before entering the pipeline.
                ProcessIsolatedUltralyticsAdapter(
                    config=vision_config, project_root=PROJECT_ROOT
                )._weights_path()
    except InputError as exc:
        print(f"ERROR: {exc.message}", file=sys.stderr)
        return exc.exit_code
    except SchemaValidationError as exc:
        print(f"ERROR: schema validation failed: {exc}", file=sys.stderr)
        return EXIT_SCHEMA
    except VisionError as exc:
        print(f"ERROR: vision input/configuration failed: {exc}", file=sys.stderr)
        return EXIT_CLI
    except ValueError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_CLI
    except FileNotFoundError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return EXIT_CLI

    include_full = bool(args.full)
    try:
        # Online execution only (evaluate separately to preserve exit codes).
        batch_result = run_dataset_request(
            jobs=prepared.jobs,
            method=args.method,
            agent_brain_mode=args.agent_brain_mode,
            include_full_trace=include_full,
            evaluate=False,
            canonical_cases=None,
            resource_bundle=resource_bundle,
            runtime_config_obj=runtime_config_obj,
            output_language=args.output_language,
            media=(
                [
                    {
                        "media_id": "cli_image_001",
                        "media_type": "image",
                        "source_type": "local_path",
                        "path": str(args.image),
                    }
                ]
                if args.image is not None
                else None
            ),
            vision_config=args.vision_config,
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
        reconfigure = getattr(sys.stdout, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")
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
