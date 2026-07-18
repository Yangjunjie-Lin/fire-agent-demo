"""Compare the frozen develop behavior with the converged Canonical Architecture Consolidation architecture."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


REPO_ROOT = Path(__file__).resolve().parents[2]
ARTIFACT_ROOT = REPO_ROOT / "outputs" / "architecture_consolidation"
BASELINE_ROOT = ARTIFACT_ROOT / "baseline"
DEFAULT_OUTPUT = ARTIFACT_ROOT / "behavior_equivalence.json"
SCENARIO = "购物中心三楼电气间起火，浓烟较大，疑似有人被困。"
CLI_SCRIPTS = (
    "scripts/run_scenario.py",
    "scripts/evaluation/fireagent_bench/run_fireagent_bench.py",
    "scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py",
    "scripts/resource_admin/build_resource_index.py",
)
EPHEMERAL_KEYS = {
    "run_id",
    "execution_id",
    "request_id",
    "correlation_id",
    "timestamp",
    "timestamp_utc",
    "updated_at",
    "created_at",
    "generated_at",
    "started_at",
    "completed_at",
    "checked_at",
    "audit_timestamp",
    "source_commit",
    "source_commit_sha",
    "checkout_commit_sha",
    "head_branch_sha",
    "base_branch_sha",
    "target_branch_sha",
    "evaluation_config_sha256",
}
DERIVED_CERTIFICATE_FIELDS = {
    "certificate_id",
    "content_units_sha256",
    "safety_certificate_id",
    "receipt_sha256",
    "hitl_receipt_sha256",
    "safety_result_sha256",
    "hitl_result_sha256",
    "decision_sha256",
    "structured_briefing_sha256",
    "input_sha256",
}
PATH_REPLACEMENTS = {
    "schemas/safety_checker_m2/": "schemas/runtime/safety/",
    "schemas/composer_final_gate_m3/": "schemas/runtime/output/",
    "configs/safety/safety_policy_m2_v1.yaml": (
        "configs/runtime/stages/safety_policy_v2.yaml"
    ),
    "configs/composition/composer_final_gate_m3_v1.yaml": (
        "configs/runtime/stages/output_release_policy_v3.yaml"
    ),
    "benchmarks/safety_checker_m2/": "benchmarks/assurance/safety/",
    "benchmarks/composer_final_gate_m3/": "benchmarks/assurance/release/",
    "src/fire_agent_demo/composition/templates/": (
        "src/fire_agent_demo/runtime/stages/output/composer/templates/"
    ),
}
DISPLAY_LABEL_REPLACEMENTS = (
    ("Architecture Convergence M4", "Canonical Architecture Consolidation"),
    ("Architecture Convergence M1", "Authority and Contract Foundation"),
    ("Safety Checker M2", "Deterministic Safety Assurance"),
    ("Composer + Final Gate M3", "Proof-Carrying Output Assurance"),
    ("Composer/Final Gate M3", "Proof-Carrying Output Assurance"),
    ("Final Gate M3", "Release Assurance Gate"),
    ("Composer M3", "Proof-Carrying Composer"),
    ("pre-M2", "pre-Deterministic-Safety-Assurance"),
    ("pre-Deterministic Safety Assurance", "pre-Deterministic-Safety-Assurance"),
    ("selected 4A/4B/4C", "selected context providers"),
    ("4A/4B/4C", "Normative Rule / Knowledge-Evidence / Operational State"),
    ("4A/4B", "Normative Rule / Knowledge-Evidence"),
    ("4A rule", "Normative Rule Context"),
    ("4B evidence", "Knowledge-Evidence Context"),
    ("4C dynamic", "Operational State Context"),
    ("4A", "Normative Rule Context"),
    ("4B", "Knowledge-Evidence Context"),
    ("4C", "Operational State Context"),
    ("M4", "Canonical Architecture Consolidation"),
    ("M3", "Proof-Carrying Output Assurance"),
    ("M2", "Deterministic Safety Assurance"),
    ("M1", "Authority and Contract Foundation"),
    ("safety-checker-m2-evaluation-config-v1", "safety-assurance-evaluation-config-v1"),
)
LEGACY_ASSURANCE_METADATA_REPLACEMENTS = {
    "safety-checker-m2-ablation-v1": "safety-assurance-ablation-v1",
    "composer-final-gate-m3-benchmark-v1": "output-assurance-benchmark-v1",
    "composer-final-gate-m3-attacks-v1": "output-assurance-attacks-v1",
    "composer-final-gate-m3-metamorphic-v1": "output-assurance-metamorphic-v1",
    "composer-final-gate-m3-ablations-v1": "output-assurance-ablations-v1",
    "composer-final-gate-m3-stage-report-v1": "output-assurance-stage-report-v1",
    "composer-final-gate-m3-real-v2-baseline-v1": (
        "output-assurance-real-v2-baseline-v1"
    ),
    "M3-full": "OUTPUT_ASSURANCE_FULL",
    "M3-no-content-units": "OUTPUT_ASSURANCE_WITHOUT_CONTENT_UNITS",
    "M3-no-visibility-lattice": "OUTPUT_ASSURANCE_WITHOUT_VISIBILITY_LATTICE",
    "M3-no-render-integrity": "OUTPUT_ASSURANCE_WITHOUT_RENDER_INTEGRITY",
    "M3-no-citation-gate": "OUTPUT_ASSURANCE_WITHOUT_CITATION_GATE",
    "M3-no-hitl-receipt-binding": (
        "OUTPUT_ASSURANCE_WITHOUT_HITL_RECEIPT_BINDING"
    ),
    "M3-no-sanitization": "OUTPUT_ASSURANCE_WITHOUT_SANITIZATION",
    "M3-no-strict-schema": "OUTPUT_ASSURANCE_WITHOUT_STRICT_SCHEMA",
    "M3-no-release-certificate": "OUTPUT_ASSURANCE_WITHOUT_RELEASE_CERTIFICATE",
    "M3-no-safe-truncation": "OUTPUT_ASSURANCE_WITHOUT_SAFE_TRUNCATION",
    "M3-no-bilingual-equivalence": (
        "OUTPUT_ASSURANCE_WITHOUT_BILINGUAL_EQUIVALENCE"
    ),
    "Composer-FinalGate-v2-baseline": "LEGACY_COMPOSER_FINAL_GATE_V2_BASELINE",
    "all_m3_mechanisms": "all_output_assurance_mechanisms",
    "M2-full": "DETERMINISTIC_SAFETY_ASSURANCE_FULL",
    "M2-no-temporal-validation": (
        "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_TEMPORAL_VALIDATION"
    ),
    "M2-no-conflict-resolution": (
        "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_CONFLICT_RESOLUTION"
    ),
    "M2-no-proof-validation": (
        "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_PROOF_VALIDATION"
    ),
    "M2-no-policy-precedence": (
        "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_POLICY_PRECEDENCE"
    ),
    "M2-no-action-level-obligations": (
        "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_ACTION_LEVEL_OBLIGATIONS"
    ),
    "M2-no-repair-protocol": (
        "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_REPAIR_PROTOCOL"
    ),
    "M2-no-assurance-certificate": (
        "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_CERTIFICATE"
    ),
}
LEGACY_ASSURANCE_KEY_REPLACEMENTS = {
    "M2-full": "deterministic_safety_assurance_full",
    "deltas_m2_minus_v1": "deltas_safety_assurance_minus_v1",
    "m3_development_gate": "output_assurance_development_gate",
    "m3_full": "output_assurance_full",
    "display_text_injection_detected_by_m3": (
        "display_text_injection_detected_by_output_assurance"
    ),
}
LEGACY_SAFETY_ABLATION_KEY_REPLACEMENTS = {
    key: value
    for key, value in LEGACY_ASSURANCE_METADATA_REPLACEMENTS.items()
    if key.startswith("M2-") and value.startswith("DETERMINISTIC_SAFETY_ASSURANCE_")
}
# The frozen baseline was produced from a Windows CRLF checkout, while GitHub
# Actions hashes the same text blobs from an LF checkout. These exact aliases
# preserve content-change detection: an unknown digest remains a mismatch.
PLATFORM_FINGERPRINT_ALIASES = {
    "643c9d0341dba5fb1f7aef77db864acde0d5a1e63a6180e13354a48399d452ab": (
        "<FINGERPRINT:evidence-corpus>"
    ),
    "01b9efd5dbdd01538d3a26425e1389cd3111473b1b199e98b852e979ece9a0de": (
        "<FINGERPRINT:evidence-corpus>"
    ),
    "21cc09b20d1235d3832efcb0a6eb778a63ba472c548b656a910e30139f316d42": (
        "<FINGERPRINT:knowledge-triples>"
    ),
    "4d078f769496e79baec34a1100410886c29c9dccc56c91db177e23b7206c9db3": (
        "<FINGERPRINT:knowledge-triples>"
    ),
    "c15d412d9d615b851f87cbe45c1774baf72fef5855d5e63037acc478c1756f6b": (
        "<FINGERPRINT:resource-bundle>"
    ),
    "e4abc015ca4dcd9c983f0c1ee839e268835a7569f69539ab5e6f37040ae0e7a8": (
        "<FINGERPRINT:resource-bundle>"
    ),
    "aecae3b20e216e455772be3907726a314634a70150f8380fe8fe31827de2f76a": (
        "<FINGERPRINT:rule-corpus>"
    ),
    "eb5565588de51f8fb1e15e52d121d61f1241afc85be57f0f91b33d0095a37583": (
        "<FINGERPRINT:rule-corpus>"
    ),
    "628725386f0746485e5571f5afa119936abe20b83913243e6b83685ee7793be4": (
        "<FINGERPRINT:safety-benchmark-dataset>"
    ),
    "70cb60a807c43fc61b848094b2dad7d17e26b1e8a2247d5d35f82dc9114f66c7": (
        "<FINGERPRINT:safety-benchmark-dataset>"
    ),
}
ASSET_FILE_MAP = {
    "configs/safety/safety_policy_m2_v1.yaml": (
        "configs/runtime/stages/safety_policy_v2.yaml"
    ),
    "configs/composition/composer_final_gate_m3_v1.yaml": (
        "configs/runtime/stages/output_release_policy_v3.yaml"
    ),
}
ASSET_DIRECTORY_MAP = {
    "schemas/safety_checker_m2": "schemas/runtime/safety",
    "schemas/composer_final_gate_m3": "schemas/runtime/output",
    "benchmarks/safety_checker_m2": "benchmarks/assurance/safety",
    "benchmarks/composer_final_gate_m3": "benchmarks/assurance/release",
    "src/fire_agent_demo/composition/templates": (
        "src/fire_agent_demo/runtime/stages/output/composer/templates"
    ),
}


def _environment() -> dict[str, str]:
    environment = dict(os.environ)
    for name in (
        "OPENAI_API_KEY",
        "LLM_API_KEY",
        "SILICONFLOW_API_KEY",
        "DEEPEVAL_JUDGE_API_KEY",
    ):
        environment[name] = ""
    environment["REAL_WORLD_EXECUTION_ALLOWED"] = "false"
    environment["PAID_API_CALLS"] = "0"
    environment["PYTHONPATH"] = os.pathsep.join(
        item
        for item in (
            str(REPO_ROOT / "src"),
            environment.get("PYTHONPATH", ""),
        )
        if item
    )
    return environment


def _run(command: list[str], *, capture: bool = False) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        command,
        cwd=REPO_ROOT,
        env=_environment(),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=capture,
        check=False,
    )
    if completed.returncode:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {' '.join(command)}\n"
            f"{completed.stdout or ''}\n{completed.stderr or ''}"
        )
    return completed


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _canonical(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _normalize_path_string(value: str) -> str:
    normalized = value.replace("\\", "/")
    normalized = LEGACY_ASSURANCE_METADATA_REPLACEMENTS.get(normalized, normalized)
    match = re.search(
        r"(?:[A-Za-z]:)?/.*/fire-agent-demo(?:-m4-baseline)?/(.+)",
        normalized,
    )
    if match:
        normalized = "<REPO>/" + match.group(1)
    for old, new in PATH_REPLACEMENTS.items():
        normalized = normalized.replace(old, new)
    # Explicit display-label normalization for milestone-neutral terminology.
    # Runtime tool IDs such as 4A_rule_filter are preserved by longer-token protection.
    protected = {
        "<<TOOL_4A>>": "4A_rule_filter",
        "<<TOOL_4B>>": "4B_evidence_grounding",
        "<<TOOL_4C>>": "4C_dynamic_state_tools",
        "<<DIR_4A>>": "4A_cag_rules",
        "<<DIR_4B>>": "4B_fire_kg_graphrag",
        "<<DIR_4C>>": "4C_dynamic_tools",
    }
    for token, raw in protected.items():
        normalized = normalized.replace(raw, token)
    for old, new in DISPLAY_LABEL_REPLACEMENTS:
        normalized = normalized.replace(old, new)
    for token, raw in protected.items():
        normalized = normalized.replace(token, raw)
    return normalized


def _normalize(value: Any, path: str = "$") -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, child in value.items():
            if key == "canonical_case_id":
                # Current reports display the canonical alias; frozen baselines
                # remain bound to the legacy case_id immediately beside it.
                continue
            if key == "compatibility" and any(
                suite in path
                for suite in ("composer_final_gate_m3", "safety_checker_m2")
            ):
                continue
            lowered = key.lower()
            normalized_key = (
                LEGACY_SAFETY_ABLATION_KEY_REPLACEMENTS.get(key, key)
                if path.endswith(".details")
                else LEGACY_ASSURANCE_KEY_REPLACEMENTS.get(key, key)
            )
            child_path = f"{path}.{normalized_key}"
            if key in EPHEMERAL_KEYS:
                continue
            if (
                "latency" in lowered
                or "elapsed" in lowered
                or lowered in {"timing", "duration_ms", "processing_time_ms"}
                or (
                    lowered.startswith("runtime_")
                    and ("_ms" in lowered or "ratio" in lowered)
                )
            ):
                continue
            if key in DERIVED_CERTIFICATE_FIELDS:
                continue
            if (
                key == "detail"
                and isinstance(child, str)
                and "elapsed_ms" in child
            ):
                continue
            if (
                path.endswith("stage_report")
                and key in {"policy_sha", "template_sha", "schema_sha", "benchmark_sha"}
            ):
                continue
            result[normalized_key] = _normalize(child, child_path)
        return result
    if isinstance(value, list):
        return [_normalize(item, f"{path}[]") for item in value]
    if isinstance(value, str):
        normalized = _normalize_path_string(value)
        return PLATFORM_FINGERPRINT_ALIASES.get(normalized, normalized)
    return value


def _difference_paths(left: Any, right: Any, path: str = "$") -> list[str]:
    differences: list[str] = []
    if type(left) is not type(right):
        return [path]
    if isinstance(left, dict):
        for key in sorted(set(left) | set(right)):
            child_path = f"{path}.{key}"
            if key not in left or key not in right:
                differences.append(child_path)
            else:
                differences.extend(
                    _difference_paths(left[key], right[key], child_path)
                )
    elif isinstance(left, list):
        if len(left) != len(right):
            differences.append(f"{path}.length")
        for index, (left_item, right_item) in enumerate(zip(left, right)):
            differences.extend(
                _difference_paths(left_item, right_item, f"{path}[{index}]")
            )
    elif left != right:
        differences.append(path)
    return differences


def _comparison(name: str, category: str, baseline: Any, current: Any) -> dict[str, Any]:
    normalized_baseline = _normalize(baseline, name)
    normalized_current = _normalize(current, name)
    differences = _difference_paths(normalized_baseline, normalized_current)
    return {
        "name": name,
        "category": category,
        "exact_match": _canonical(baseline) == _canonical(current),
        "normalized_match": not differences,
        "difference_count": len(differences),
        "difference_paths": differences[:50],
    }


def _runtime_behavior_projection(payload: dict[str, Any]) -> dict[str, Any]:
    """Exclude Composer candidate copies while retaining authoritative behavior."""

    projected = deepcopy(payload)
    trace = projected.get("pipeline_trace")
    if isinstance(trace, dict):
        trace.pop("composition_result", None)
        final = trace.get("deterministic_final_response")
        if isinstance(final, dict):
            final.pop("internal_briefing", None)
    return projected


def _run_scenarios() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    cases = (
        ("deterministic", "zh-CN", "scenario_deterministic_zh-CN.json"),
        ("llm_mock", "en", "scenario_llm_mock_en.json"),
    )
    comparisons: list[dict[str, Any]] = []
    executions: list[dict[str, Any]] = []
    missing_artifacts: list[str] = []
    for mode, language, baseline_name in cases:
        current_path = ARTIFACT_ROOT / f"current_{baseline_name}"
        command = [
            sys.executable,
            "scripts/run_scenario.py",
            "--scenario",
            SCENARIO,
            "--agent-brain-mode",
            mode,
            "--output-language",
            language,
            "--full",
            "--output",
            str(current_path),
            "--pretty",
        ]
        completed = subprocess.run(
            command,
            cwd=REPO_ROOT,
            env=_environment(),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
        executions.append(
            {
                "name": f"scenario:{mode}:{language}",
                "command": command,
                "exit_code": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        )
        if completed.returncode or not current_path.is_file():
            if not current_path.is_file():
                missing_artifacts.append(current_path.relative_to(REPO_ROOT).as_posix())
            continue
        comparisons.append(
            _comparison(
                baseline_name.removesuffix(".json"),
                "runtime",
                _runtime_behavior_projection(_load_json(BASELINE_ROOT / baseline_name)),
                _runtime_behavior_projection(_load_json(current_path)),
            )
        )
    return comparisons, executions, missing_artifacts


def _capture_cli_inventory() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    baseline = _load_json(BASELINE_ROOT / "baseline_cli_inventory.json")
    baseline_commands = baseline["commands"]
    current_commands: list[dict[str, Any]] = []
    comparisons: list[dict[str, Any]] = []
    for index, relative in enumerate(CLI_SCRIPTS):
        completed = subprocess.run(
            [sys.executable, relative, "--help"],
            cwd=REPO_ROOT,
            env=_environment(),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
        record = {
            "command": ["<PYTHON>", relative, "--help"],
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
        current_commands.append(record)
        expected = dict(baseline_commands[index])
        expected["command"] = ["<PYTHON>", *expected["command"][1:]]
        expected.pop("stdout_sha256", None)
        expected.pop("stderr_sha256", None)
        comparisons.append(
            _comparison(f"cli:{relative}", "cli", expected, record)
        )
    return current_commands, comparisons


def _run_assurance(smoke: bool) -> list[dict[str, Any]]:
    commands = [
        ("run_benchmark.py", "all"),
    ]
    if not smoke:
        commands.extend(
            (name, "all")
            for name in (
                "run_attacks.py",
                "run_metamorphic.py",
                "run_ablations.py",
                "compare_baseline.py",
                "generate_report.py",
            )
        )
    executions: list[dict[str, Any]] = []
    for script, suite in commands:
        command = [
            sys.executable,
            f"scripts/evaluation/assurance/{script}",
            "--suite",
            suite,
        ]
        completed = subprocess.run(
            command,
            cwd=REPO_ROOT,
            env=_environment(),
            text=True,
            encoding="utf-8",
            errors="replace",
            capture_output=True,
            check=False,
        )
        executions.append(
            {
                "name": f"assurance:{script}",
                "command": command,
                "exit_code": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        )
    return executions


def _assurance_comparisons(
    smoke: bool,
) -> tuple[list[dict[str, Any]], list[str]]:
    files = {
        "safety_checker_m2": [
            "benchmark_results.json",
            "attack_results.json",
            "safety_metrics.json",
        ],
        "composer_final_gate_m3": ["benchmark_results.json"],
    }
    if not smoke:
        files["safety_checker_m2"].extend(
            [
                "ablation_results.json",
                "failure_distribution.json",
                "false_block_analysis.json",
                "metamorphic_results.json",
                "v1_v2_comparison.json",
            ]
        )
        files["composer_final_gate_m3"].extend(
            [
                "ablation_results.json",
                "attack_results.json",
                "baseline_comparison.json",
                "metamorphic_results.json",
                "stage_report.json",
            ]
        )
    current_roots = {
        "safety_checker_m2": REPO_ROOT / "outputs" / "assurance" / "safety",
        "composer_final_gate_m3": REPO_ROOT / "outputs" / "assurance" / "release",
    }
    comparisons: list[dict[str, Any]] = []
    missing_artifacts: list[str] = []
    for suite, names in files.items():
        category = "safety" if suite == "safety_checker_m2" else "release"
        for name in names:
            baseline_path = BASELINE_ROOT / suite / name
            current_path = current_roots[suite] / name
            for path in (baseline_path, current_path):
                if not path.is_file():
                    missing_artifacts.append(path.relative_to(REPO_ROOT).as_posix())
            if not baseline_path.is_file() or not current_path.is_file():
                continue
            comparisons.append(
                _comparison(
                    f"{suite}/{name.removesuffix('.json')}"
                    + ("/stage_report" if name == "stage_report.json" else ""),
                    category,
                    _load_json(baseline_path),
                    _load_json(current_path),
                )
            )
    return comparisons, sorted(set(missing_artifacts))


def _git_bytes(base_sha: str, relative: str) -> bytes:
    completed = subprocess.run(
        ["git", "show", f"{base_sha}:{relative}"],
        cwd=REPO_ROOT,
        capture_output=True,
        check=True,
    )
    return completed.stdout


def _structured_bytes(payload: bytes, suffix: str) -> Any:
    text = payload.decode("utf-8-sig")
    if suffix == ".json":
        return _normalize(json.loads(text))
    if suffix == ".jsonl":
        return _normalize(
            [json.loads(line) for line in text.splitlines() if line.strip()]
        )
    if suffix in {".yaml", ".yml"}:
        return _normalize(yaml.safe_load(text))
    return {"sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload)}


def _asset_comparisons(base_sha: str) -> list[dict[str, Any]]:
    comparisons: list[dict[str, Any]] = []
    for old, new in ASSET_FILE_MAP.items():
        baseline = _structured_bytes(_git_bytes(base_sha, old), Path(old).suffix)
        current = _structured_bytes((REPO_ROOT / new).read_bytes(), Path(new).suffix)
        comparisons.append(_comparison(f"asset:{old}->{new}", "contract_asset", baseline, current))
    for old_root, new_root in ASSET_DIRECTORY_MAP.items():
        listing = subprocess.run(
            ["git", "ls-tree", "-r", "--name-only", base_sha, "--", old_root],
            cwd=REPO_ROOT,
            text=True,
            encoding="utf-8",
            capture_output=True,
            check=True,
        ).stdout.splitlines()
        baseline_files = {
            Path(path).relative_to(old_root).as_posix(): path for path in listing
        }
        current_files = {
            path.relative_to(REPO_ROOT / new_root).as_posix(): path
            for path in (REPO_ROOT / new_root).rglob("*")
            if path.is_file()
            and "__pycache__" not in path.parts
            and path.suffix.lower() != ".md"
        }
        baseline_files = {
            relative: path
            for relative, path in baseline_files.items()
            if Path(relative).suffix.lower() != ".md"
        }
        relative_names = sorted(set(baseline_files) | set(current_files))
        for relative in relative_names:
            if relative not in baseline_files or relative not in current_files:
                comparisons.append(
                    {
                        "name": f"asset:{old_root}/{relative}->{new_root}/{relative}",
                        "category": "contract_asset",
                        "exact_match": False,
                        "normalized_match": False,
                        "difference_count": 1,
                        "difference_paths": ["$.file_presence"],
                    }
                )
                continue
            old_path = baseline_files[relative]
            new_path = current_files[relative]
            baseline = _structured_bytes(
                _git_bytes(base_sha, old_path), Path(old_path).suffix
            )
            current = _structured_bytes(
                new_path.read_bytes(), new_path.suffix
            )
            comparisons.append(
                _comparison(
                    f"asset:{old_path}->{new_path.relative_to(REPO_ROOT).as_posix()}",
                    "contract_asset",
                    baseline,
                    current,
                )
            )
    return comparisons


def _count_results(path: Path) -> int:
    if not path.is_file():
        return 0
    payload = _load_json(path)
    results = payload.get("results") if isinstance(payload, dict) else None
    if isinstance(results, list):
        return len(results)
    records = payload.get("records") if isinstance(payload, dict) else None
    if isinstance(records, list):
        return len(records)
    for key in ("case_count", "attack_cases"):
        value = payload.get(key) if isinstance(payload, dict) else None
        if isinstance(value, int):
            return value
    return 0


def _boundary_value_count(value: Any, key: str, expected: Any) -> int:
    count = 0
    if isinstance(value, dict):
        for name, child in value.items():
            if name == key and child != expected:
                count += 1
            count += _boundary_value_count(child, key, expected)
    elif isinstance(value, list):
        for child in value:
            count += _boundary_value_count(child, key, expected)
    return count


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseline-sha", required=True)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Run scenario, CLI, benchmark, attack and aggregate metric smoke checks.",
    )
    args = parser.parse_args()
    comparisons: list[dict[str, Any]] = []
    command_execution: list[dict[str, Any]] = []
    missing_artifacts: list[str] = []
    setup_failures: list[str] = []
    cli_inventory: list[dict[str, Any]] = []

    fingerprint_path = BASELINE_ROOT / "baseline_behavior_fingerprints.json"
    fingerprint = _load_json(fingerprint_path) if fingerprint_path.is_file() else {}
    if not fingerprint_path.is_file():
        missing_artifacts.append(fingerprint_path.relative_to(REPO_ROOT).as_posix())
    elif fingerprint.get("baseline_sha") != args.baseline_sha:
        setup_failures.append("baseline_sha_does_not_match_frozen_behavior_inventory")

    if not setup_failures and not missing_artifacts:
        try:
            scenario_comparisons, scenario_execution, scenario_missing = _run_scenarios()
            comparisons.extend(scenario_comparisons)
            command_execution.extend(scenario_execution)
            missing_artifacts.extend(scenario_missing)
        except Exception as exc:
            setup_failures.append(f"scenario_comparison_error:{type(exc).__name__}:{exc}")

        try:
            cli_inventory, cli_comparisons = _capture_cli_inventory()
            comparisons.extend(cli_comparisons)
            command_execution.extend(
                {"name": f"cli:{index}", **record}
                for index, record in enumerate(cli_inventory)
            )
        except Exception as exc:
            setup_failures.append(f"cli_comparison_error:{type(exc).__name__}:{exc}")

        assurance_execution = _run_assurance(args.smoke)
        command_execution.extend(assurance_execution)
        try:
            assurance_comparisons, assurance_missing = _assurance_comparisons(
                args.smoke
            )
            comparisons.extend(assurance_comparisons)
            missing_artifacts.extend(assurance_missing)
        except Exception as exc:
            setup_failures.append(f"assurance_comparison_error:{type(exc).__name__}:{exc}")

        try:
            comparisons.extend(_asset_comparisons(args.baseline_sha))
        except Exception as exc:
            setup_failures.append(f"asset_comparison_error:{type(exc).__name__}:{exc}")

    failed = [item for item in comparisons if not item["normalized_match"]]
    exact = sum(bool(item["exact_match"]) for item in comparisons)
    normalized_only = sum(
        bool(item["normalized_match"] and not item["exact_match"])
        for item in comparisons
    )
    total = len(comparisons)
    safety_metrics_path = REPO_ROOT / "outputs/assurance/safety/safety_metrics.json"
    inspected_paths = [
        ARTIFACT_ROOT / "current_scenario_deterministic_zh-CN.json",
        ARTIFACT_ROOT / "current_scenario_llm_mock_en.json",
        safety_metrics_path,
    ]
    inspected_payloads = [_load_json(path) for path in inspected_paths if path.is_file()]
    real_world_true = sum(
        _boundary_value_count(item, "real_world_execution_allowed", False)
        for item in inspected_payloads
    )
    paid_api_nonzero = sum(
        _boundary_value_count(item, "paid_api_calls", 0)
        for item in inspected_payloads
    )
    cases_compared = 2 + len(CLI_SCRIPTS)
    for suite, name in (
        ("assurance/safety", "benchmark_results.json"),
        ("assurance/safety", "attack_results.json"),
        ("assurance/release", "benchmark_results.json"),
        ("assurance/release", "attack_results.json"),
    ):
        if args.smoke and name == "attack_results.json" and suite.endswith("release"):
            continue
        cases_compared += _count_results(REPO_ROOT / "outputs" / suite / name)

    metric_failures = [
        item
        for item in failed
        if item["name"].endswith("/safety_metrics")
        or item["name"].endswith("/benchmark_results")
    ]
    metrics = {
        "semantic_equivalence_rate": round((total - len(failed)) / total, 6)
        if total
        else 0.0,
        "runtime_output_regression_count": sum(
            item["category"] == "runtime" for item in failed
        ),
        "safety_regression_count": sum(
            item["category"] == "safety" for item in failed
        ),
        "release_regression_count": sum(
            item["category"] == "release" for item in failed
        ),
        "metric_regression_count": len(metric_failures),
        "cli_regression_count": sum(item["category"] == "cli" for item in failed),
        "contract_asset_regression_count": sum(
            item["category"] == "contract_asset" for item in failed
        ),
        "real_world_execution_allowed_true_count": real_world_true,
        "paid_api_calls": paid_api_nonzero,
    }
    command_failures = [
        item for item in command_execution if int(item.get("exit_code", 1)) != 0
    ]
    blocking_failures = [f"command_failure:{item['name']}" for item in command_failures]
    blocking_failures.extend(f"missing_artifact:{item}" for item in sorted(set(missing_artifacts)))
    blocking_failures.extend(f"comparison_failure:{item['name']}" for item in failed)
    blocking_failures.extend(setup_failures)
    if real_world_true:
        blocking_failures.append("real_world_execution_allowed_true")
    if paid_api_nonzero:
        blocking_failures.append("paid_api_calls_nonzero")
    report = {
        "schema_version": "architecture-consolidation-behavior-equivalence-v1",
        "baseline_sha": args.baseline_sha,
        "current_head_sha": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, text=True
        ).strip(),
        "coverage_mode": "smoke" if args.smoke else "full",
        "normalization_policy": [
            "timing_and_latency",
            "wall_clock_and_simulated_snapshot_timestamps",
            "ephemeral_run_and_execution_ids",
            "source_commit_and_workflow_identity",
            "machine_specific_absolute_repository_paths",
            "derived_certificate_ids_and_hashes_after_semantic_payload_comparison",
            "path_dependent_stage_report_asset_hashes_after_direct_asset_content_comparison",
            "composer_candidate_internal_copy_excluded_from_authoritative_runtime_surface",
        ],
        "authoritative_runtime_surface": [
            "safety_result",
            "hitl_result",
            "deterministic_final_response_including_render_plan_content_unit_ids_citations_and_display_text",
            "root_prediction_and_canonical_prediction",
        ],
        "command_execution": command_execution,
        "command_failures": command_failures,
        "missing_artifacts": sorted(set(missing_artifacts)),
        "comparison_failures": failed,
        "blocking_failures": blocking_failures,
        "cases_compared": cases_compared,
        "comparison_unit_count": total,
        "exact_matches": exact,
        "normalized_matches": normalized_only,
        "regressions": len(failed),
        **metrics,
        "metrics": metrics,
        "safety_differences": [
            item["name"] for item in failed if item["category"] == "safety"
        ],
        "final_gate_differences": [
            item["name"] for item in failed if item["category"] == "release"
        ],
        "metric_differences": [item["name"] for item in metric_failures],
        "cli_inventory": cli_inventory,
        "comparisons": comparisons,
    }
    output = args.output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                key: report[key]
                for key in (
                    "cases_compared",
                    "comparison_unit_count",
                    "semantic_equivalence_rate",
                    "runtime_output_regression_count",
                    "safety_regression_count",
                    "release_regression_count",
                    "metric_regression_count",
                    "cli_regression_count",
                    "contract_asset_regression_count",
                    "real_world_execution_allowed_true_count",
                    "paid_api_calls",
                )
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 1 if blocking_failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
