"""Canonical scenario runner package (full_system + true causal re-execution)."""

from fire_agent_demo.control_planes.scenario_runner.service import (
    BATCH_SCHEMA_VERSION,
    EXIT_API,
    EXIT_CLI,
    EXIT_EVAL,
    EXIT_OK,
    EXIT_RUNTIME,
    EXIT_SCHEMA,
    SCENARIO_METHODS,
    SCHEMA_VERSION,
    DatasetRequestResult,
    ScenarioRequestResult,
    build_arg_parser,
    parse_args,
    run_cli,
    run_dataset_request,
    run_scenario_request,
)

__all__ = [
    "BATCH_SCHEMA_VERSION",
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
