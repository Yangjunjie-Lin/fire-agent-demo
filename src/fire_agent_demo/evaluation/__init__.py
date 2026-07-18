"""Deprecated evaluation control-plane import path."""

from fire_agent_demo.compatibility import warn_deprecated_import

warn_deprecated_import(
    "fire_agent_demo.evaluation",
    "fire_agent_demo.control_planes.evaluation",
)

from fire_agent_demo.control_planes.evaluation import (
    ABLATION_MODES,
    DEFAULT_EVALUATION_OUTPUT_DIR,
    DEFAULT_SCENARIO_MATRIX_PATH,
    DEFAULT_SCENARIO_MATRIX_V2_PATH,
    build_compact_ablation_report,
    build_compact_evaluation_summary,
    build_markdown_evaluation_report,
    evaluate_ablation_matrix,
    evaluate_ablation_matrix_file,
    evaluate_ablation_scenario,
    evaluate_scenario,
    evaluate_scenario_matrix,
    evaluate_scenario_matrix_file,
    generate_evaluation_report_files,
    load_scenario_matrix,
    summarize_evaluation,
    write_evaluation_report_files,
)

__all__ = [
    "ABLATION_MODES",
    "DEFAULT_EVALUATION_OUTPUT_DIR",
    "DEFAULT_SCENARIO_MATRIX_PATH",
    "DEFAULT_SCENARIO_MATRIX_V2_PATH",
    "build_compact_ablation_report",
    "build_compact_evaluation_summary",
    "build_markdown_evaluation_report",
    "evaluate_ablation_matrix",
    "evaluate_ablation_matrix_file",
    "evaluate_ablation_scenario",
    "evaluate_scenario",
    "evaluate_scenario_matrix",
    "evaluate_scenario_matrix_file",
    "generate_evaluation_report_files",
    "load_scenario_matrix",
    "summarize_evaluation",
    "write_evaluation_report_files",
]
