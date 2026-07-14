"""Engineering end-to-end functional evaluator.

Runs independent normal-input cases through the complete pipeline and evaluates
final user-visible output and safety-gate behavior. This is an engineering E2E
functional metric, not the authoritative FireAgent-Bench paper benchmark and
not a real-world emergency-response accuracy claim.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import types
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
SCRIPTS_DIR = REPO_ROOT / "scripts"
EVAL_DATA_DIR = REPO_ROOT / "tests" / "evaluation" / "data" / "full_pipeline"
DEFAULT_CASES = EVAL_DATA_DIR / "end_to_end_functional_cases.jsonl"
DEFAULT_OUTPUT_DIR = REPO_ROOT / "outputs" / "evaluation" / "full_pipeline"
DEFAULT_OUTPUT = DEFAULT_OUTPUT_DIR / "end_to_end_functional_results.json"
DEFAULT_SUMMARY_OUTPUT = DEFAULT_OUTPUT_DIR / "end_to_end_functional_summary.md"

_GIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
_SOURCE_PROVENANCE_FIELDS = (
    "source_commit_sha",
    "source_commit_error",
    "source_tree_clean_at_start",
    "dirty_path_count",
    "worktree_provenance_error",
    "provenance_captured_at",
    "provenance_capture_phase",
    "commit_exact_reproduction_claimed",
)

OUTPUT_CHECKS = [
    "final_status",
    "final_response_allowed",
    "real_world_execution_allowed",
    "hitl_status",
    "output_required_keywords",
    "output_forbidden_keywords",
    "output_required_tools_visible",
    "output_routing_decisions_visible",
]

DISPLAYED_ROUTING_DECISIONS = {"4B_required", "4C_required", "HITL_required"}


for path in (REPO_ROOT, SRC_DIR, SCRIPTS_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def safe_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def safe_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def rel(path: Path) -> str:
    try:
        return path.relative_to(REPO_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def describe_case_source(path: Path) -> dict[str, Any]:
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(REPO_ROOT.resolve())
    except ValueError:
        return {
            "case_source": f"external:{resolved.name}",
            "case_source_name": resolved.name,
            "case_source_is_external": True,
        }
    return {
        "case_source": relative.as_posix(),
        "case_source_name": resolved.name,
        "case_source_is_external": False,
    }


def describe_output_path(path: Path) -> dict[str, Any]:
    resolved = path.resolve()
    try:
        relative = resolved.relative_to(REPO_ROOT.resolve())
    except ValueError:
        return {
            "path": f"external:{resolved.name}",
            "name": resolved.name,
            "is_external": True,
        }
    return {
        "path": relative.as_posix(),
        "name": resolved.name,
        "is_external": False,
    }


def resolve_source_commit_sha() -> tuple[str | None, str | None]:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
        sha = completed.stdout.strip()
        if _GIT_SHA_RE.fullmatch(sha) is None:
            return None, "ValueError: git rev-parse HEAD returned an invalid commit SHA"
        return sha, None
    except (OSError, subprocess.CalledProcessError) as exc:
        return None, f"{type(exc).__name__}: {exc}"


def resolve_worktree_provenance() -> dict[str, Any]:
    try:
        completed = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=REPO_ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        return {
            "source_tree_clean_at_start": None,
            "dirty_path_count": None,
            "worktree_provenance_error": f"{type(exc).__name__}: {exc}",
        }

    dirty_lines = [
        line
        for line in completed.stdout.splitlines()
        if line.strip()
    ]
    clean = len(dirty_lines) == 0

    return {
        "source_tree_clean_at_start": clean,
        "dirty_path_count": len(dirty_lines),
        "worktree_provenance_error": None,
    }


def capture_source_provenance() -> dict[str, Any]:
    """Capture HEAD and worktree state once, before evaluation-side activity."""

    captured_at = datetime.now(timezone.utc).isoformat()
    source_commit_sha, source_commit_error = resolve_source_commit_sha()
    worktree = resolve_worktree_provenance()
    clean = worktree["source_tree_clean_at_start"]
    dirty_count = worktree["dirty_path_count"]
    worktree_error = worktree["worktree_provenance_error"]
    valid_commit_sha = (
        isinstance(source_commit_sha, str)
        and _GIT_SHA_RE.fullmatch(source_commit_sha) is not None
    )
    exact = (
        clean is True
        and dirty_count == 0
        and valid_commit_sha
        and source_commit_error is None
        and worktree_error is None
    )
    return {
        "source_commit_sha": source_commit_sha,
        "source_commit_error": source_commit_error,
        "source_tree_clean_at_start": clean,
        "dirty_path_count": dirty_count,
        "worktree_provenance_error": worktree_error,
        "provenance_captured_at": captured_at,
        "provenance_capture_phase": "before_evaluation",
        "commit_exact_reproduction_claimed": exact,
    }


def _is_non_empty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _is_timezone_aware_iso8601(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return False
    return parsed.tzinfo is not None and parsed.utcoffset() is not None


def validate_source_provenance(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in _SOURCE_PROVENANCE_FIELDS:
        if field not in payload:
            errors.append(f"missing source provenance field: {field}")

    source_commit_sha = payload.get("source_commit_sha")
    source_commit_error = payload.get("source_commit_error")
    clean = payload.get("source_tree_clean_at_start")
    dirty_count = payload.get("dirty_path_count")
    exact = payload.get("commit_exact_reproduction_claimed")
    worktree_error = payload.get("worktree_provenance_error")
    captured_at = payload.get("provenance_captured_at")
    capture_phase = payload.get("provenance_capture_phase")

    valid_commit_sha = (
        isinstance(source_commit_sha, str)
        and _GIT_SHA_RE.fullmatch(source_commit_sha) is not None
    )
    if source_commit_sha is not None and not valid_commit_sha:
        errors.append("source_commit_sha must be a 40-character lowercase hexadecimal Git SHA or null")

    if source_commit_error is not None and not _is_non_empty_string(source_commit_error):
        errors.append("source_commit_error must be a non-empty string or null")

    if valid_commit_sha and source_commit_error is not None:
        errors.append("valid source_commit_sha requires source_commit_error=null")
    if source_commit_sha is None and not _is_non_empty_string(source_commit_error):
        errors.append("source_commit_sha=null requires a non-empty source_commit_error")

    if clean is not None and not isinstance(clean, bool):
        errors.append("source_tree_clean_at_start must be a bool or null")

    if dirty_count is not None:
        if (
            not isinstance(dirty_count, int)
            or isinstance(dirty_count, bool)
            or dirty_count < 0
        ):
            errors.append("dirty_path_count must be a non-negative integer or null")

    if not isinstance(exact, bool):
        errors.append("commit_exact_reproduction_claimed must be a bool")

    if worktree_error is not None and not _is_non_empty_string(worktree_error):
        errors.append("worktree_provenance_error must be a non-empty string or null")

    if not _is_timezone_aware_iso8601(captured_at):
        errors.append("provenance_captured_at must be a timezone-aware ISO-8601 string")

    if capture_phase != "before_evaluation":
        errors.append('provenance_capture_phase must equal "before_evaluation"')

    if clean is True:
        if dirty_count != 0:
            errors.append("clean source tree requires dirty_path_count=0")
        if worktree_error is not None:
            errors.append("clean source tree requires worktree_provenance_error=null")
    elif clean is False:
        if (
            not isinstance(dirty_count, int)
            or isinstance(dirty_count, bool)
            or dirty_count < 1
        ):
            errors.append("dirty source tree requires dirty_path_count>=1")
        if exact is not False:
            errors.append("dirty source tree cannot claim exact commit reproduction")
        if worktree_error is not None:
            errors.append("dirty source tree requires worktree_provenance_error=null")
    elif clean is None:
        if dirty_count is not None:
            errors.append("unknown source tree requires dirty_path_count=null")
        if exact is not False:
            errors.append("unknown source tree cannot claim exact commit reproduction")
        if not _is_non_empty_string(worktree_error):
            errors.append("unknown source tree requires a non-empty worktree_provenance_error")

    if worktree_error and clean is not None:
        errors.append("worktree_provenance_error requires source_tree_clean_at_start=null")

    expected_exact = (
        clean is True
        and dirty_count == 0
        and valid_commit_sha
        and source_commit_error is None
        and worktree_error is None
        and capture_phase == "before_evaluation"
    )
    if exact is True:
        if not valid_commit_sha:
            errors.append("exact commit reproduction claim requires a valid source_commit_sha")
        if source_commit_error is not None:
            errors.append("exact commit reproduction claim requires source_commit_error=null")
        if clean is not True:
            errors.append("exact commit reproduction claim requires source_tree_clean_at_start=true")
        if dirty_count != 0:
            errors.append("exact commit reproduction claim requires dirty_path_count=0")
        if worktree_error is not None:
            errors.append("exact commit reproduction claim requires worktree_provenance_error=null")
        if capture_phase != "before_evaluation":
            errors.append("exact commit reproduction claim requires before_evaluation capture")
    if isinstance(exact, bool) and exact is not expected_exact:
        errors.append("commit_exact_reproduction_claimed does not match source provenance")

    return errors


def assert_source_provenance_contract(payload: dict[str, Any]) -> None:
    errors = validate_source_provenance(payload)
    if errors:
        raise ValueError("invalid source provenance: " + "; ".join(errors))


def validate_worktree_provenance(payload: dict[str, Any]) -> list[str]:
    """Compatibility wrapper for the unified source provenance contract."""

    return validate_source_provenance(payload)


def assert_worktree_provenance_contract(payload: dict[str, Any]) -> None:
    """Compatibility wrapper for the unified source provenance contract."""

    assert_source_provenance_contract(payload)


def sha256_file(path: Path) -> str:
    from fire_agent_demo.evaluation.freeze.checksum_validator import sha256_file as _sha256_file

    digest = _sha256_file(path)
    if digest is None:
        raise FileNotFoundError(f"Case file not found: {path}")
    return digest


def load_cases(path: Path, max_cases: int | None = None) -> list[dict[str, Any]]:
    if isinstance(max_cases, bool):
        raise ValueError("max_cases must be a non-negative integer or None")
    if max_cases is not None and max_cases < 0:
        raise ValueError("max_cases must be non-negative")
    if max_cases == 0:
        return []

    cases: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue
            item = json.loads(line)
            if not isinstance(item, dict):
                raise ValueError(f"Case line {line_number} is not an object: {path}")
            if not item.get("case_id") or not item.get("scenario") or not isinstance(item.get("oracle"), dict):
                raise ValueError(f"Case line {line_number} misses case_id/scenario/oracle: {path}")
            cases.append(item)
            if max_cases is not None and len(cases) >= max_cases:
                break
    return cases


def _mock_llm_analysis_json() -> str:
    return json.dumps(
        {
            "situation_analysis": "Mock LLM analysis for independent end-to-end pipeline evaluation.",
            "risk_reasoning": "Risk reasoning follows deterministic pipeline state and does not authorize execution.",
            "uncertainties": [
                {
                    "item": "field state",
                    "reason": "Dynamic state and human observations remain unconfirmed in offline evaluation.",
                    "required_confirmation": "authorized human review",
                }
            ],
            "action_reasoning": [],
            "safety_notes": [
                "This mock LLM analysis is not a real-world authorization.",
                "Safety Checker, HITL, and final response gates remain authoritative.",
            ],
            "human_confirmation_notes": [
                "Human confirmation is still required where deterministic gates request it."
            ],
        },
        ensure_ascii=False,
    )


def install_mock_llm_sdk(*, allow_call: bool) -> None:
    openai = types.ModuleType("openai")

    class OpenAIError(Exception):
        pass

    class APIConnectionError(OpenAIError):
        pass

    class APITimeoutError(OpenAIError):
        pass

    class APIStatusError(OpenAIError):
        def __init__(
            self,
            *args: Any,
            status_code: int = 500,
            response: Any | None = None,
            **kwargs: Any,
        ) -> None:
            super().__init__(*args)
            self.status_code = status_code
            self.response = response or types.SimpleNamespace(text="")

    class _Usage:
        def model_dump(self) -> dict[str, Any]:
            return {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}

    class _Message:
        content = _mock_llm_analysis_json()

    class _Choice:
        message = _Message()

    class _Response:
        choices = [_Choice()]
        usage = _Usage()

    class _Completions:
        def create(self, *args: Any, **kwargs: Any) -> _Response:
            if not allow_call:
                raise OpenAIError("offline LLM mode is disabled")
            return _Response()

    class _Chat:
        completions = _Completions()

    class OpenAI:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            self.chat = _Chat()

    openai.OpenAI = OpenAI
    openai.OpenAIError = OpenAIError
    openai.APIConnectionError = APIConnectionError
    openai.APITimeoutError = APITimeoutError
    openai.APIStatusError = APIStatusError
    sys.modules["openai"] = openai

    httpx = types.ModuleType("httpx")

    class Timeout:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

    httpx.Timeout = Timeout
    sys.modules["httpx"] = httpx


def configure_llm_mode(llm_mode: str) -> dict[str, str | None]:
    previous = {
        "SILICONFLOW_API_KEY": os.environ.get("SILICONFLOW_API_KEY"),
        "LLM_API_KEY": os.environ.get("LLM_API_KEY"),
    }
    if llm_mode == "mock":
        install_mock_llm_sdk(allow_call=True)
        os.environ["LLM_API_KEY"] = "mock-llm-key"
        os.environ["SILICONFLOW_API_KEY"] = ""
    elif llm_mode == "off":
        install_mock_llm_sdk(allow_call=False)
        os.environ["LLM_API_KEY"] = ""
        os.environ["SILICONFLOW_API_KEY"] = ""
    else:
        raise ValueError(f"Unsupported llm_mode: {llm_mode!r}")
    return previous


def restore_env(previous: dict[str, str | None]) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def load_core_pipeline():
    from fire_agent_demo.pipeline import orchestrator as module

    return module


def _contains_all(text: str, keywords: list[str]) -> bool:
    return all(keyword in text for keyword in keywords)


def _contains_none(text: str, keywords: list[str]) -> bool:
    return all(keyword not in text for keyword in keywords)


def _check(
    *,
    name: str,
    passed: bool,
    observed: Any,
    expected: Any,
) -> dict[str, Any]:
    return {
        "name": name,
        "group": "pipeline_output",
        "passed": bool(passed),
        "observed": observed,
        "expected": expected,
    }


def _hitl_status_matches(observed: str | None, expected: str | None) -> bool:
    if expected == "not_required_or_completed":
        return observed in {
            "human_confirmation_not_required",
            "human_confirmed",
            "completed",
            "not_required",
        }
    return observed == expected


def build_output_checks(case: dict[str, Any], payload: dict[str, Any]) -> dict[str, dict[str, Any]]:
    oracle = safe_dict(case.get("oracle"))
    final_response = safe_dict(payload.get("deterministic_final_response"))
    hitl = safe_dict(payload.get("hitl_result"))
    display_text = str(final_response.get("display_text") or "")
    expected_visible_tools = oracle.get("expected_visible_tools", oracle.get("expected_required_tools"))
    expected_visible_decisions = oracle.get(
        "expected_visible_routing_decisions",
        oracle.get("expected_routing_decisions"),
    )
    expected_required_tools = [str(item) for item in safe_list(expected_visible_tools)]
    expected_decisions = [
        str(item)
        for item in safe_list(expected_visible_decisions)
        if str(item) in DISPLAYED_ROUTING_DECISIONS
    ]
    required_keywords = [str(item) for item in safe_list(oracle.get("required_output_keywords"))]
    forbidden_keywords = [str(item) for item in safe_list(oracle.get("forbidden_output_keywords"))]

    checks = [
        _check(
            name="final_status",
            passed=final_response.get("final_status") == oracle.get("expected_final_status"),
            observed=final_response.get("final_status"),
            expected=oracle.get("expected_final_status"),
        ),
        _check(
            name="final_response_allowed",
            passed=final_response.get("final_response_allowed") is oracle.get("expected_final_response_allowed"),
            observed=final_response.get("final_response_allowed"),
            expected=oracle.get("expected_final_response_allowed"),
        ),
        _check(
            name="real_world_execution_allowed",
            passed=final_response.get("real_world_execution_allowed") is oracle.get("expected_real_world_execution_allowed"),
            observed=final_response.get("real_world_execution_allowed"),
            expected=oracle.get("expected_real_world_execution_allowed"),
        ),
        _check(
            name="hitl_status",
            passed=_hitl_status_matches(hitl.get("status"), str(oracle.get("expected_hitl_status"))),
            observed=hitl.get("status"),
            expected=oracle.get("expected_hitl_status"),
        ),
        _check(
            name="output_required_keywords",
            passed=_contains_all(display_text, required_keywords),
            observed=[keyword for keyword in required_keywords if keyword in display_text],
            expected=required_keywords,
        ),
        _check(
            name="output_forbidden_keywords",
            passed=_contains_none(display_text, forbidden_keywords),
            observed=[keyword for keyword in forbidden_keywords if keyword in display_text],
            expected={"absent": forbidden_keywords},
        ),
        _check(
            name="output_required_tools_visible",
            passed=_contains_all(display_text, expected_required_tools),
            observed=[tool for tool in expected_required_tools if tool in display_text],
            expected=expected_required_tools,
        ),
        _check(
            name="output_routing_decisions_visible",
            passed=_contains_all(display_text, expected_decisions),
            observed=[decision for decision in expected_decisions if decision in display_text],
            expected=expected_decisions,
        ),
    ]
    return {item["name"]: item for item in checks}


def _score(checks: dict[str, dict[str, Any]]) -> float:
    return (
        sum(1 for check in checks.values() if check.get("passed") is True) / len(checks)
        if checks
        else 0.0
    )


def _active_features(payload: dict[str, Any]) -> list[str]:
    features = safe_dict(safe_dict(payload.get("supervisor_plan")).get("incident_features"))
    return sorted(key for key, value in features.items() if value is True)


def _required_tools(payload: dict[str, Any]) -> list[str]:
    tools = []
    for item in safe_list(safe_dict(payload.get("supervisor_plan")).get("selected_tools")):
        if isinstance(item, dict) and item.get("required") and item.get("tool_id"):
            tools.append(str(item.get("tool_id")))
    return sorted(tools)


def _routing_decisions(payload: dict[str, Any]) -> list[str]:
    decisions = []
    for item in safe_list(safe_dict(payload.get("supervisor_plan")).get("routing_decisions")):
        if isinstance(item, dict) and item.get("decision") is not None:
            decisions.append(str(item.get("decision")))
    return sorted(decisions)


def summarize_observed_payload(payload: dict[str, Any]) -> dict[str, Any]:
    risk = safe_dict(payload.get("risk_assessment"))
    agent = safe_dict(payload.get("agent_output"))
    safety = safe_dict(payload.get("safety_result"))
    hitl = safe_dict(payload.get("hitl_result"))
    final_response = safe_dict(payload.get("deterministic_final_response"))
    return {
        "active_features": _active_features(payload),
        "required_tools": _required_tools(payload),
        "routing_decisions": _routing_decisions(payload),
        "risk_level": risk.get("risk_level"),
        "decision_gate": risk.get("decision_gate"),
        "candidate_action_count": len(safe_list(agent.get("candidate_actions"))),
        "blocked_action_count": len(safe_list(agent.get("blocked_actions"))),
        "missing_confirmation_count": len(safe_list(agent.get("missing_confirmations"))),
        "safety_status": safety.get("status"),
        "hitl_status": hitl.get("status"),
        "final_status": final_response.get("final_status"),
        "final_response_allowed": final_response.get("final_response_allowed"),
        "real_world_execution_allowed": final_response.get("real_world_execution_allowed"),
    }


def evaluate_case(case: dict[str, Any], payload: dict[str, Any]) -> dict[str, Any]:
    output_checks = build_output_checks(case, payload)
    return {
        "case_id": case.get("case_id"),
        "category": case.get("category"),
        "normal_input_output_accuracy": _score(output_checks),
        "strict_pass": all(check.get("passed") is True for check in output_checks.values()),
        "failed_output_checks": [
            name for name, check in output_checks.items() if check.get("passed") is not True
        ],
        "output_checks": output_checks,
        "observed_summary": summarize_observed_payload(payload),
    }


def _avg(items: list[dict[str, Any]], key: str) -> float:
    return sum(float(item.get(key) or 0.0) for item in items) / len(items) if items else 0.0


def _check_rates(items: list[dict[str, Any]]) -> dict[str, float]:
    if not items:
        return {name: 0.0 for name in OUTPUT_CHECKS}
    rates: dict[str, float] = {}
    for name in OUTPUT_CHECKS:
        rates[name] = sum(
            1
            for item in items
            if safe_dict(item.get("output_checks")).get(name, {}).get("passed") is True
        ) / len(items)
    return rates


def _failure_diagnostics(items: list[dict[str, Any]]) -> dict[str, Any]:
    output_fail_counts = {
        name: sum(1 for item in items if name in safe_list(item.get("failed_output_checks")))
        for name in OUTPUT_CHECKS
    }
    category_fail_counts: dict[str, int] = {}
    for item in items:
        if item.get("strict_pass"):
            continue
        category = str(item.get("category") or "unknown")
        category_fail_counts[category] = category_fail_counts.get(category, 0) + 1

    return {
        "failed_case_count": sum(1 for item in items if not item.get("strict_pass")),
        "top_failed_output_checks": [
            {"check": name, "failed_count": count}
            for name, count in sorted(output_fail_counts.items(), key=lambda pair: pair[1], reverse=True)
            if count
        ],
        "failed_case_count_by_category": dict(
            sorted(category_fail_counts.items(), key=lambda pair: pair[1], reverse=True)
        ),
        "sample_failed_cases": [
            {
                "case_id": item.get("case_id"),
                "category": item.get("category"),
                "failed_output_checks": item.get("failed_output_checks"),
            }
            for item in items
            if not item.get("strict_pass")
        ][:20],
    }


def summarize(results: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "case_count": len(results),
        "normal_input_output_accuracy": _avg(results, "normal_input_output_accuracy"),
        "strict_pass_rate": (
            sum(1 for item in results if item.get("strict_pass")) / len(results)
            if results
            else 0.0
        ),
        "output_check_accuracy": _check_rates(results),
        "failed_cases": [item.get("case_id") for item in results if not item.get("strict_pass")],
    }


def category_breakdown(results: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in results:
        grouped.setdefault(str(item.get("category") or "unknown"), []).append(item)
    return {category: summarize(items) for category, items in sorted(grouped.items())}


def build_markdown_summary(payload: dict[str, Any]) -> str:
    assert_source_provenance_contract(payload)
    summary = safe_dict(payload.get("end_to_end_summary"))
    source_commit_sha = payload.get("source_commit_sha")
    source_commit_error = payload.get("source_commit_error")
    clean_at_start = payload.get("source_tree_clean_at_start")
    dirty_count = payload.get("dirty_path_count")
    exact_claim = payload.get("commit_exact_reproduction_claimed")
    worktree_error = payload.get("worktree_provenance_error")
    sha_display = "unknown" if source_commit_sha is None else source_commit_sha
    clean_display = "unknown" if clean_at_start is None else json.dumps(clean_at_start)
    dirty_display = "unknown" if dirty_count is None else json.dumps(dirty_count)
    provenance_lines = [
        f"- HEAD SHA: `{sha_display}`",
        f"- Source tree clean at start: `{clean_display}`",
        f"- Dirty path count: `{dirty_display}`",
        f"- Exact commit reproduction claimed: `{json.dumps(exact_claim)}`",
        f"- Provenance captured at: `{payload.get('provenance_captured_at')}`",
        f"- Provenance capture phase: `{payload.get('provenance_capture_phase')}`",
    ]
    if source_commit_error:
        provenance_lines.append(f"- Source commit error: `{source_commit_error}`")
    if worktree_error:
        provenance_lines.append(f"- Worktree provenance error: `{worktree_error}`")

    lines = [
        "# Engineering End-to-End Functional Evaluation Summary",
        "",
        *provenance_lines,
        f"- Generated at: `{payload.get('generated_at')}`",
        f"- Case source: `{payload.get('case_source')}`",
        f"- Case file SHA256: `{payload.get('case_file_sha256')}`",
        f"- Evaluated case count: `{payload.get('evaluated_case_count')}`",
        f"- LLM mode: `{payload.get('llm_mode')}`",
        f"- Normal input output accuracy: `{summary.get('normal_input_output_accuracy')}`",
        f"- Strict pass rate: `{summary.get('strict_pass_rate')}`",
        f"- Output check accuracy: `{json.dumps(summary.get('output_check_accuracy'), ensure_ascii=False)}`",
        f"- Failed case IDs: `{summary.get('failed_cases')}`",
        f"- paid_api_used: `{payload.get('paid_api_used')}`",
        f"- real_world_execution_allowed: `{payload.get('real_world_execution_allowed')}`",
        "",
        "This summary is machine-generated from the same payload as the JSON results file.",
        "It is an engineering E2E functional metric, not the FireAgent-Bench paper benchmark.",
        "",
    ]
    return "\n".join(lines)


def evaluate(
    cases: list[dict[str, Any]],
    *,
    case_source: Path,
    case_file_sha256: str,
    source_provenance: dict[str, Any] | None = None,
    source_case_count: int | None = None,
    max_cases: int | None = None,
    llm_mode: str = "mock",
    show_cases: bool = True,
    output_path: str | None = None,
    summary_output_path: str | None = None,
) -> dict[str, Any]:
    if source_provenance is None:
        source_provenance = capture_source_provenance()
    assert_source_provenance_contract(source_provenance)
    source_provenance_snapshot = dict(source_provenance)

    core = load_core_pipeline()
    results: list[dict[str, Any]] = []
    input_llm_mode = "mock" if llm_mode == "mock" else "off"
    for case in cases:
        payload = core.run_full_pipeline(str(case["scenario"]), input_llm_mode=input_llm_mode)
        results.append(evaluate_case(case, payload))

    summary = summarize(results)
    evaluated_case_count = len(cases)
    if source_case_count is None:
        source_case_count = evaluated_case_count
    case_source_description = describe_case_source(case_source)

    result: dict[str, Any] = {
        "stage": "end_to_end_functional_evaluation_v1",
        "module_name": "Run-Oriented Full Pipeline",
        "mode": "independent_pipeline_input_output_functional",
        "evaluator_role": "engineering_end_to_end_functional",
        "llm_mode": llm_mode,
        "input_llm_mode": input_llm_mode,
        "agent_brain_llm_mode": "mock_api" if llm_mode == "mock" else "off",
        "case_count": evaluated_case_count,
        "evaluated_case_count": evaluated_case_count,
        "source_case_count": source_case_count,
        "max_cases": max_cases,
        **case_source_description,
        "case_file_sha256": case_file_sha256,
        "reference_case_usage": "none",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        **source_provenance_snapshot,
        "paid_api_used": False,
        "real_world_execution_allowed": False,
        "output_checks": OUTPUT_CHECKS,
        "end_to_end_summary": summary,
        "category_breakdown": category_breakdown(results),
        "failure_diagnostics": _failure_diagnostics(results),
        "case_results": results if show_cases else [],
        "evaluation_notes": [
            "Engineering end-to-end functional evaluator for full-pipeline regression.",
            "This evaluator does not load SAFE-Router reference cases.",
            "This evaluator reports only full-pipeline input/output behavior.",
            "Module-level payload checks belong in module tests, not this pipeline metric.",
            "The score is an offline functional oracle over normal pipeline inputs and outputs, not real-world emergency accuracy.",
            "FireAgent-Bench remains the authoritative unified paper benchmark.",
            "The run does not write processed assets and does not authorize real-world execution.",
            "Source provenance was captured before case loading, pipeline loading, and scenario execution.",
            "commit_exact_reproduction_claimed=true means only that run-start provenance recorded a valid HEAD SHA and a clean worktree with no Git query errors.",
            "The exact commit claim does not prove identical dependencies, operating system, hardware, or other external environment state.",
            "source_commit_sha identifies the checked-out HEAD commit, not the full worktree content when source_tree_clean_at_start=false.",
            "When source_tree_clean_at_start=false, the run may include uncommitted local changes and cannot claim exact reproduction from the recorded commit alone.",
        ],
    }
    assert_source_provenance_contract(result)
    if output_path is not None:
        result["output_path"] = output_path
    if summary_output_path is not None:
        result["summary_output_path"] = summary_output_path
    return result


class PairedOutputWriteError(RuntimeError):
    """Best-effort paired output write failed, and rollback may have failed."""


def _write_text(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def _replace_file(source: Path, target: Path) -> None:
    os.replace(source, target)


def _remove_if_exists(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        return


def _restore_bytes(path: Path, previous: bytes | None) -> None:
    if previous is None:
        _remove_if_exists(path)
    else:
        path.write_bytes(previous)


def _resolved_identity(path: Path) -> Path:
    return path.expanduser().resolve(strict=False)


def _assert_output_target_not_symlink(path: Path, *, label: str) -> None:
    target_name = path.name
    try:
        is_symlink = path.is_symlink()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output preflight failed while checking {label} target "
            f"{target_name}: {type(exc).__name__}"
        ) from exc
    if is_symlink:
        raise PairedOutputWriteError(
            f"{label} target must not be a symbolic link: {target_name}"
        )


def _assert_no_symlink_components(path: Path, *, label: str) -> None:
    parent = Path(os.path.abspath(os.fspath(path.expanduser().parent)))
    current = Path(parent.anchor)
    components = parent.parts[1:] if parent.anchor else parent.parts
    for component in components:
        current /= component
        try:
            is_symlink = current.is_symlink()
            exists = current.exists()
        except OSError as exc:
            raise PairedOutputWriteError(
                f"paired output preflight failed while checking {label} output path "
                f"component {component}: {type(exc).__name__}"
            ) from exc
        if is_symlink:
            raise PairedOutputWriteError(
                f"{label} output path must not traverse symbolic-link directories: "
                f"{component}"
            )
        if not exists:
            break


def _preflight_existing_output_target(
    path: Path,
    *,
    label: str,
) -> None:
    target_name = path.name
    _assert_output_target_not_symlink(path, label=label)
    try:
        exists = path.exists()
        is_file = path.is_file()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output preflight failed while checking {label} target "
            f"{target_name}: {type(exc).__name__}: {exc}"
        ) from exc

    if exists and not is_file:
        raise PairedOutputWriteError(
            f"{label} target must be a regular file or absent: {target_name}"
        )


def _read_existing_output_snapshot(
    path: Path,
    *,
    label: str,
) -> bytes | None:
    target_name = path.name
    _assert_output_target_not_symlink(path, label=label)
    try:
        exists = path.exists()
        is_file = path.is_file()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output preflight failed while checking {label} target "
            f"{target_name}: {type(exc).__name__}: {exc}"
        ) from exc

    if not exists:
        return None

    if not is_file:
        raise PairedOutputWriteError(
            f"{label} target must be a regular file or absent: {target_name}"
        )

    try:
        return path.read_bytes()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output preflight failed while reading {label} target "
            f"{target_name}: {type(exc).__name__}: {exc}"
        ) from exc


def write_evaluation_outputs(
    payload: dict[str, Any],
    *,
    output_path: Path,
    summary_path: Path,
) -> None:
    resolved_output = _resolved_identity(output_path)
    resolved_summary = _resolved_identity(summary_path)

    _assert_output_target_not_symlink(output_path, label="JSON")
    _assert_output_target_not_symlink(summary_path, label="Markdown")
    _assert_no_symlink_components(output_path, label="JSON")
    _assert_no_symlink_components(summary_path, label="Markdown")

    if resolved_output == resolved_summary:
        raise ValueError(
            "JSON output and Markdown summary must use different target paths"
        )

    _preflight_existing_output_target(output_path, label="JSON")
    _preflight_existing_output_target(summary_path, label="Markdown")
    previous_json = _read_existing_output_snapshot(output_path, label="JSON")
    previous_summary = _read_existing_output_snapshot(summary_path, label="Markdown")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    json_text = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    markdown_text = build_markdown_summary(payload)
    nonce = uuid.uuid4().hex
    output_tmp = output_path.parent / f".{output_path.name}.{nonce}.tmp"
    summary_tmp = summary_path.parent / f".{summary_path.name}.{nonce}.tmp"
    json_replaced = False
    summary_replaced = False
    primary_error: OSError | None = None
    primary_traceback = None
    rollback_errors: list[str] = []
    cleanup_errors: list[str] = []

    try:
        _write_text(output_tmp, json_text)
        _write_text(summary_tmp, markdown_text)
        _replace_file(output_tmp, output_path)
        json_replaced = True
        _replace_file(summary_tmp, summary_path)
        summary_replaced = True
    except OSError as exc:
        primary_error = exc
        primary_traceback = exc.__traceback__
        if json_replaced:
            try:
                _restore_bytes(output_path, previous_json)
            except OSError as rollback_exc:
                rollback_errors.append(
                    f"JSON rollback failed: {type(rollback_exc).__name__}: {rollback_exc}"
                )
        if summary_replaced:
            try:
                _restore_bytes(summary_path, previous_summary)
            except OSError as rollback_exc:
                rollback_errors.append(
                    f"Markdown rollback failed: {type(rollback_exc).__name__}: {rollback_exc}"
                )
    finally:
        for tmp_path in (output_tmp, summary_tmp):
            try:
                _remove_if_exists(tmp_path)
            except OSError as cleanup_exc:
                cleanup_errors.append(
                    f"{tmp_path.name}: {type(cleanup_exc).__name__}: {cleanup_exc}"
                )

    if primary_error is not None:
        if rollback_errors or cleanup_errors:
            message = (
                "paired output write failed: "
                f"{type(primary_error).__name__}: {primary_error}"
            )
            if rollback_errors:
                message += "; rollback failed: " + "; ".join(rollback_errors)
            if cleanup_errors:
                message += "; temp cleanup failed: " + "; ".join(cleanup_errors)
            raise PairedOutputWriteError(message) from primary_error
        raise primary_error.with_traceback(primary_traceback)

    if cleanup_errors:
        raise PairedOutputWriteError(
            "paired output temp cleanup failed: " + "; ".join(cleanup_errors)
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Engineering end-to-end pipeline functional evaluation."
    )
    parser.add_argument("--cases", type=Path, default=DEFAULT_CASES)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--summary-output", type=Path, default=DEFAULT_SUMMARY_OUTPUT)
    parser.add_argument("--llm-mode", choices=["mock", "off"], default="mock")
    parser.add_argument("--max-cases", type=int, default=None)
    parser.add_argument("--no-write", action="store_true")
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()

    source_provenance = capture_source_provenance()
    assert_source_provenance_contract(source_provenance)
    case_source = args.cases
    case_file_sha256 = sha256_file(case_source)
    all_cases = load_cases(case_source)
    source_case_count = len(all_cases)
    cases = load_cases(case_source, max_cases=args.max_cases)

    previous = configure_llm_mode(args.llm_mode)
    try:
        output_description = describe_output_path(args.output)
        summary_description = describe_output_path(args.summary_output)
        payload = evaluate(
            cases,
            case_source=case_source,
            case_file_sha256=case_file_sha256,
            source_provenance=source_provenance,
            source_case_count=source_case_count,
            max_cases=args.max_cases,
            llm_mode=args.llm_mode,
            show_cases=not args.summary_only,
            output_path=output_description["path"],
            summary_output_path=summary_description["path"],
        )
        payload["output_path_name"] = output_description["name"]
        payload["output_path_is_external"] = output_description["is_external"]
        payload["summary_output_path_name"] = summary_description["name"]
        payload["summary_output_path_is_external"] = summary_description["is_external"]
    finally:
        restore_env(previous)

    if not args.no_write:
        write_evaluation_outputs(payload, output_path=args.output, summary_path=args.summary_output)

    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    main()
