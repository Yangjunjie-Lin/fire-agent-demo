"""Engineering end-to-end functional evaluator.

Runs independent normal-input cases through the complete pipeline and evaluates
final user-visible output and safety-gate behavior. This is an engineering E2E
functional metric, not the authoritative FireAgent-Bench paper benchmark and
not a real-world emergency-response accuracy claim.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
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
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_PROVENANCE_CAPTURE_SCOPES = {"case_path_entry", "preloaded_cases_entry"}
_CASE_SOURCE_BINDING_SCOPES = {
    "single_read_case_bundle",
    "caller_supplied_preloaded_cases",
}
_E2E_ORACLE_REQUIRED_FIELDS = (
    "expected_final_status",
    "expected_final_response_allowed",
    "expected_real_world_execution_allowed",
    "expected_hitl_status",
    "expected_visible_tools",
    "expected_visible_routing_decisions",
    "required_output_keywords",
    "forbidden_output_keywords",
)
_E2E_ORACLE_STRING_FIELDS = (
    "expected_final_status",
    "expected_hitl_status",
)
_E2E_ORACLE_BOOL_FIELDS = (
    "expected_final_response_allowed",
    "expected_real_world_execution_allowed",
)
_E2E_ORACLE_LIST_FIELDS = (
    "expected_visible_tools",
    "expected_visible_routing_decisions",
    "required_output_keywords",
    "forbidden_output_keywords",
)
_SOURCE_PROVENANCE_FIELDS = (
    "source_commit_sha",
    "source_commit_sha_after",
    "source_commit_error",
    "source_commit_after_error",
    "source_commit_stable_during_capture",
    "source_commit_stability_error",
    "source_tree_clean_at_start",
    "dirty_path_count",
    "git_status_entry_count",
    "worktree_provenance_error",
    "provenance_captured_at",
    "provenance_capture_phase",
    "provenance_capture_scope",
    "commit_exact_reproduction_claimed",
    "commit_exact_reproduction_scope",
)

_COMMIT_EXACT_REPRODUCTION_SCOPE = "git_visible_repository_state"
_EVALUATION_LLM_MODES = {"off", "mock"}
METRIC_CONTRACT_VERSION = "engineering_e2e_output_v2"
_RUNTIME_GUARD_ENV = "FIRE_AGENT_E2E_NETWORK_LLM_DISABLED"
_LLM_API_KEY_ENV_VARS = (
    "SILICONFLOW_API_KEY",
    "LLM_API_KEY",
    "OPENAI_API_KEY",
)
# Process-local only: serializes os.environ mutation across threads in one
# Python process. Distinct processes have independent environments and do not
# share this lock. This is not a distributed or cross-process lock.
_EVALUATION_LLM_RUNTIME_LOCK = threading.RLock()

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

class PairedOutputWriteError(RuntimeError):
    """Best-effort paired output write failed, and rollback may have failed."""


class EvaluationRuntimeIsolationError(RuntimeError):
    """Engineering off/mock evaluation detected network/API runtime evidence."""


_BUNDLE_SEAL = object()


@dataclass(frozen=True)
class _LoadedCaseBundle:
    raw_bytes: bytes
    raw_sha256: str
    raw_size_bytes: int
    source_label: str
    _seal: object = field(repr=False, compare=False)


@dataclass(frozen=True)
class OutputFileSnapshot:
    existed: bool
    content: bytes | None
    sha256: str | None
    size_bytes: int | None


@dataclass(frozen=True)
class OutputTargetPreflight:
    output_path: Path
    summary_path: Path
    resolved_output: Path
    resolved_summary: Path
    output_identity_key: str
    summary_identity_key: str
    output_snapshot: OutputFileSnapshot
    summary_snapshot: OutputFileSnapshot

    @property
    def previous_json(self) -> bytes | None:
        """Compatibility view over the JSON snapshot's previous content."""

        return self.output_snapshot.content

    @property
    def previous_summary(self) -> bytes | None:
        """Compatibility view over the Markdown snapshot's previous content."""

        return self.summary_snapshot.content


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


def _safe_resolve_for_description(path: Path) -> tuple[Path | None, str | None]:
    try:
        return path.expanduser().resolve(strict=False), None
    except (OSError, RuntimeError) as exc:
        return None, type(exc).__name__


def describe_output_path(
    path: Path,
    *,
    resolved_path: Path | None = None,
) -> dict[str, Any]:
    resolved = resolved_path
    resolution_error: str | None = None
    if resolved is None:
        resolved, resolution_error = _safe_resolve_for_description(path)
    if resolved is None:
        return {
            "path": f"external:{path.name}",
            "name": path.name,
            "is_external": True,
            "path_resolution_error": resolution_error,
        }
    repo_resolved, repo_resolution_error = _safe_resolve_for_description(REPO_ROOT)
    if repo_resolved is None:
        return {
            "path": f"external:{resolved.name}",
            "name": resolved.name,
            "is_external": True,
            "path_resolution_error": repo_resolution_error,
        }
    try:
        relative = resolved.relative_to(repo_resolved)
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
        return None, f"{type(exc).__name__}: git rev-parse HEAD failed"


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
            "git_status_entry_count": None,
            "worktree_provenance_error": (
                f"{type(exc).__name__}: git status --porcelain failed"
            ),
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
        "git_status_entry_count": len(dirty_lines),
        "worktree_provenance_error": None,
    }


def capture_source_provenance(
    *,
    capture_scope: str = "case_path_entry",
) -> dict[str, Any]:
    """Capture a stable HEAD/worktree snapshot before evaluation-side activity."""

    if capture_scope not in _PROVENANCE_CAPTURE_SCOPES:
        raise ValueError(
            "capture_scope must be one of: case_path_entry, preloaded_cases_entry"
        )

    captured_at = datetime.now(timezone.utc).isoformat()
    source_commit_sha, source_commit_error = resolve_source_commit_sha()
    worktree = resolve_worktree_provenance()
    source_commit_sha_after, source_commit_after_error = resolve_source_commit_sha()
    clean = worktree["source_tree_clean_at_start"]
    dirty_count = worktree["dirty_path_count"]
    git_status_entry_count = worktree["git_status_entry_count"]
    worktree_error = worktree["worktree_provenance_error"]
    valid_commit_sha = _valid_git_sha(source_commit_sha)
    valid_commit_sha_after = _valid_git_sha(source_commit_sha_after)
    if source_commit_error is not None and source_commit_after_error is not None:
        stable = False
        stability_error = "HEAD before and after queries failed"
    elif source_commit_error is not None:
        stable = False
        stability_error = "HEAD before query failed"
    elif source_commit_after_error is not None:
        stable = False
        stability_error = "HEAD after query failed"
    elif source_commit_sha != source_commit_sha_after:
        stable = False
        stability_error = "HEAD changed during provenance capture"
    else:
        stable = True
        stability_error = None
    exact = (
        clean is True
        and dirty_count == 0
        and valid_commit_sha
        and valid_commit_sha_after
        and source_commit_sha == source_commit_sha_after
        and source_commit_error is None
        and source_commit_after_error is None
        and stable is True
        and stability_error is None
        and worktree_error is None
    )
    return {
        "source_commit_sha": source_commit_sha,
        "source_commit_sha_after": source_commit_sha_after,
        "source_commit_error": source_commit_error,
        "source_commit_after_error": source_commit_after_error,
        "source_commit_stable_during_capture": stable,
        "source_commit_stability_error": stability_error,
        "source_tree_clean_at_start": clean,
        "dirty_path_count": dirty_count,
        "git_status_entry_count": git_status_entry_count,
        "worktree_provenance_error": worktree_error,
        "provenance_captured_at": captured_at,
        "provenance_capture_phase": "before_evaluation",
        "provenance_capture_scope": capture_scope,
        "commit_exact_reproduction_claimed": exact,
        "commit_exact_reproduction_scope": _COMMIT_EXACT_REPRODUCTION_SCOPE,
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


def _valid_git_sha(value: Any) -> bool:
    return isinstance(value, str) and _GIT_SHA_RE.fullmatch(value) is not None


def validate_source_provenance(payload: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    for field in _SOURCE_PROVENANCE_FIELDS:
        if field not in payload:
            errors.append(f"missing source provenance field: {field}")

    source_commit_sha = payload.get("source_commit_sha")
    source_commit_sha_after = payload.get("source_commit_sha_after")
    source_commit_error = payload.get("source_commit_error")
    source_commit_after_error = payload.get("source_commit_after_error")
    stable = payload.get("source_commit_stable_during_capture")
    stability_error = payload.get("source_commit_stability_error")
    clean = payload.get("source_tree_clean_at_start")
    dirty_count = payload.get("dirty_path_count")
    git_status_entry_count = payload.get("git_status_entry_count")
    exact = payload.get("commit_exact_reproduction_claimed")
    exact_scope = payload.get("commit_exact_reproduction_scope")
    worktree_error = payload.get("worktree_provenance_error")
    captured_at = payload.get("provenance_captured_at")
    capture_phase = payload.get("provenance_capture_phase")
    capture_scope = payload.get("provenance_capture_scope")

    valid_commit_sha = _valid_git_sha(source_commit_sha)
    valid_commit_sha_after = _valid_git_sha(source_commit_sha_after)
    if source_commit_sha is not None and not valid_commit_sha:
        errors.append("source_commit_sha must be a 40-character lowercase hexadecimal Git SHA or null")
    if source_commit_sha_after is not None and not valid_commit_sha_after:
        errors.append(
            "source_commit_sha_after must be a 40-character lowercase hexadecimal Git SHA or null"
        )

    if source_commit_error is not None and not _is_non_empty_string(source_commit_error):
        errors.append("source_commit_error must be a non-empty string or null")
    if source_commit_after_error is not None and not _is_non_empty_string(
        source_commit_after_error
    ):
        errors.append("source_commit_after_error must be a non-empty string or null")

    if valid_commit_sha and source_commit_error is not None:
        errors.append("valid source_commit_sha requires source_commit_error=null")
    if source_commit_sha is None and not _is_non_empty_string(source_commit_error):
        errors.append("source_commit_sha=null requires a non-empty source_commit_error")
    if valid_commit_sha_after and source_commit_after_error is not None:
        errors.append(
            "valid source_commit_sha_after requires source_commit_after_error=null"
        )
    if source_commit_sha_after is None and not _is_non_empty_string(
        source_commit_after_error
    ):
        errors.append(
            "source_commit_sha_after=null requires a non-empty source_commit_after_error"
        )

    if not isinstance(stable, bool):
        errors.append("source_commit_stable_during_capture must be a bool")
    if stability_error is not None and not _is_non_empty_string(stability_error):
        errors.append("source_commit_stability_error must be a non-empty string or null")
    if stable is True:
        if not valid_commit_sha or not valid_commit_sha_after:
            errors.append("stable HEAD capture requires two valid commit SHAs")
        if source_commit_sha != source_commit_sha_after:
            errors.append("stable HEAD capture requires matching before and after SHAs")
        if source_commit_error is not None or source_commit_after_error is not None:
            errors.append("stable HEAD capture requires both HEAD errors to be null")
        if stability_error is not None:
            errors.append("stable HEAD capture requires source_commit_stability_error=null")
    elif stable is False and not _is_non_empty_string(stability_error):
        errors.append("unstable HEAD capture requires a non-empty stability error")

    if clean is not None and not isinstance(clean, bool):
        errors.append("source_tree_clean_at_start must be a bool or null")

    if dirty_count is not None:
        if (
            not isinstance(dirty_count, int)
            or isinstance(dirty_count, bool)
            or dirty_count < 0
        ):
            errors.append("dirty_path_count must be a non-negative integer or null")

    if git_status_entry_count is not None:
        if (
            not isinstance(git_status_entry_count, int)
            or isinstance(git_status_entry_count, bool)
            or git_status_entry_count < 0
        ):
            errors.append(
                "git_status_entry_count must be a non-negative integer or null"
            )

    if git_status_entry_count != dirty_count:
        errors.append("git_status_entry_count must equal dirty_path_count")

    if not isinstance(exact, bool):
        errors.append("commit_exact_reproduction_claimed must be a bool")

    if exact_scope != _COMMIT_EXACT_REPRODUCTION_SCOPE:
        errors.append(
            "commit_exact_reproduction_scope must equal "
            f'"{_COMMIT_EXACT_REPRODUCTION_SCOPE}"'
        )

    if worktree_error is not None and not _is_non_empty_string(worktree_error):
        errors.append("worktree_provenance_error must be a non-empty string or null")

    if not _is_timezone_aware_iso8601(captured_at):
        errors.append("provenance_captured_at must be a timezone-aware ISO-8601 string")

    if capture_phase != "before_evaluation":
        errors.append('provenance_capture_phase must equal "before_evaluation"')
    if capture_scope not in _PROVENANCE_CAPTURE_SCOPES:
        errors.append(
            "provenance_capture_scope must equal case_path_entry or preloaded_cases_entry"
        )

    if clean is True:
        if dirty_count != 0:
            errors.append("clean source tree requires dirty_path_count=0")
        if git_status_entry_count != 0:
            errors.append("clean source tree requires git_status_entry_count=0")
        if worktree_error is not None:
            errors.append("clean source tree requires worktree_provenance_error=null")
    elif clean is False:
        if (
            not isinstance(dirty_count, int)
            or isinstance(dirty_count, bool)
            or dirty_count < 1
        ):
            errors.append("dirty source tree requires dirty_path_count>=1")
        if (
            not isinstance(git_status_entry_count, int)
            or isinstance(git_status_entry_count, bool)
            or git_status_entry_count < 1
        ):
            errors.append("dirty source tree requires git_status_entry_count>=1")
        if exact is not False:
            errors.append("dirty source tree cannot claim exact commit reproduction")
        if worktree_error is not None:
            errors.append("dirty source tree requires worktree_provenance_error=null")
    elif clean is None:
        if dirty_count is not None:
            errors.append("unknown source tree requires dirty_path_count=null")
        if git_status_entry_count is not None:
            errors.append("unknown source tree requires git_status_entry_count=null")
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
        and valid_commit_sha_after
        and source_commit_sha == source_commit_sha_after
        and source_commit_error is None
        and source_commit_after_error is None
        and stable is True
        and stability_error is None
        and worktree_error is None
        and capture_phase == "before_evaluation"
    )
    if exact is True:
        if not valid_commit_sha:
            errors.append("exact commit reproduction claim requires a valid source_commit_sha")
        if source_commit_error is not None:
            errors.append("exact commit reproduction claim requires source_commit_error=null")
        if not valid_commit_sha_after:
            errors.append(
                "exact commit reproduction claim requires a valid source_commit_sha_after"
            )
        if source_commit_after_error is not None:
            errors.append(
                "exact commit reproduction claim requires source_commit_after_error=null"
            )
        if stable is not True:
            errors.append("exact commit reproduction claim requires stable HEAD capture")
        if source_commit_sha != source_commit_sha_after:
            errors.append("exact commit reproduction claim requires matching HEAD SHAs")
        if stability_error is not None:
            errors.append(
                "exact commit reproduction claim requires source_commit_stability_error=null"
            )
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


def validate_case_source_binding(
    *,
    binding_scope: Any,
    bytes_bound: Any,
    case_file_sha256: Any,
    case_file_size_bytes: Any,
    source_case_count: Any,
    evaluated_case_count: Any,
) -> list[str]:
    """Validate how case objects are bound to caller-supplied file metadata."""

    errors: list[str] = []
    if (
        not isinstance(binding_scope, str)
        or binding_scope not in _CASE_SOURCE_BINDING_SCOPES
    ):
        errors.append(
            "case_source_binding_scope must equal single_read_case_bundle or "
            "caller_supplied_preloaded_cases"
        )
    if not isinstance(bytes_bound, bool):
        errors.append("case_source_bytes_bound must be a bool")

    valid_sha = (
        case_file_sha256 is None
        or (
            isinstance(case_file_sha256, str)
            and _SHA256_RE.fullmatch(case_file_sha256) is not None
        )
    )
    if not valid_sha:
        errors.append(
            "case_file_sha256 must be a 64-character lowercase hexadecimal "
            "SHA256 string or null"
        )

    valid_size = (
        case_file_size_bytes is None
        or (
            isinstance(case_file_size_bytes, int)
            and not isinstance(case_file_size_bytes, bool)
            and case_file_size_bytes >= 0
        )
    )
    if not valid_size:
        errors.append("case_file_size_bytes must be a non-negative integer or null")

    valid_source_count = (
        isinstance(source_case_count, int)
        and not isinstance(source_case_count, bool)
        and source_case_count >= 0
    )
    if not valid_source_count:
        errors.append("source_case_count must be a non-negative integer")

    valid_evaluated_count = (
        isinstance(evaluated_case_count, int)
        and not isinstance(evaluated_case_count, bool)
        and evaluated_case_count >= 0
    )
    if not valid_evaluated_count:
        errors.append("evaluated_case_count must be a non-negative integer")

    if (
        valid_source_count
        and valid_evaluated_count
        and source_case_count < evaluated_case_count
    ):
        errors.append("source_case_count must be >= evaluated_case_count")

    if binding_scope == "single_read_case_bundle":
        if bytes_bound is not True:
            errors.append(
                "single_read_case_bundle requires case_source_bytes_bound=true"
            )
        if case_file_sha256 is None:
            errors.append("single_read_case_bundle requires case_file_sha256")
        if case_file_size_bytes is None:
            errors.append("single_read_case_bundle requires case_file_size_bytes")
    elif binding_scope == "caller_supplied_preloaded_cases":
        if bytes_bound is not False:
            errors.append(
                "caller_supplied_preloaded_cases requires "
                "case_source_bytes_bound=false"
            )

    return errors


def assert_case_source_binding_contract(
    *,
    binding_scope: Any,
    bytes_bound: Any,
    case_file_sha256: Any,
    case_file_size_bytes: Any,
    source_case_count: Any,
    evaluated_case_count: Any,
) -> None:
    errors = validate_case_source_binding(
        binding_scope=binding_scope,
        bytes_bound=bytes_bound,
        case_file_sha256=case_file_sha256,
        case_file_size_bytes=case_file_size_bytes,
        source_case_count=source_case_count,
        evaluated_case_count=evaluated_case_count,
    )
    if errors:
        raise ValueError("invalid case source binding: " + "; ".join(errors))


def sha256_file(path: Path) -> str:
    from fire_agent_demo.evaluation.freeze.checksum_validator import sha256_file as _sha256_file

    digest = _sha256_file(path)
    if digest is None:
        raise FileNotFoundError(f"Case file not found: {path}")
    return digest


def _safe_short_text_for_error(value: str, *, limit: int = 80) -> str:
    safe = "".join(
        character
        if character.isprintable() and character not in "\r\n\t"
        else "?"
        for character in value
    )
    return safe[:limit]


def _safe_case_id_for_error(case_id: str, *, limit: int = 80) -> str:
    return _safe_short_text_for_error(case_id, limit=limit)


def _safe_oracle_token_for_error(value: str, *, limit: int = 80) -> str:
    return _safe_short_text_for_error(value, limit=limit)


def _validate_source_label(source_label: Any) -> str:
    if (
        not isinstance(source_label, str)
        or not source_label.strip()
        or len(source_label) > 120
        or source_label in {".", ".."}
        or "/" in source_label
        or "\\" in source_label
        or any(not character.isprintable() for character in source_label)
    ):
        raise ValueError("source_label must be a safe short label")
    return source_label


def _case_location(line_number: int | None) -> str:
    return "Oracle" if line_number is None else f"Case line {line_number} oracle"


def validate_e2e_oracle(
    oracle: Any,
    *,
    line_number: int | None = None,
) -> list[str]:
    """Validate the independent minimum contract used by engineering E2E scoring."""

    location = _case_location(line_number)
    if not isinstance(oracle, dict):
        return [f"{location} must be an object"]

    errors: list[str] = []
    for field in _E2E_ORACLE_REQUIRED_FIELDS:
        if field not in oracle:
            errors.append(f"{location}.{field} is required")

    for field in _E2E_ORACLE_STRING_FIELDS:
        if field not in oracle:
            continue
        value = oracle[field]
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{location}.{field} must be a non-empty string")

    for field in _E2E_ORACLE_BOOL_FIELDS:
        if field not in oracle:
            continue
        if not isinstance(oracle[field], bool):
            errors.append(f"{location}.{field} must be a bool")

    for field in _E2E_ORACLE_LIST_FIELDS:
        if field not in oracle:
            continue
        value = oracle[field]
        if not isinstance(value, list):
            errors.append(f"{location}.{field} must be a list")
            continue

        seen: set[str] = set()
        for item_index, item in enumerate(value, start=1):
            if not isinstance(item, str) or not item.strip():
                errors.append(
                    f"{location}.{field}[{item_index}] must be a non-empty string"
                )
                continue
            normalized = item.strip()
            if normalized in seen:
                errors.append(
                    f"{location}.{field} contains duplicate value at item "
                    f"{item_index}: {_safe_case_id_for_error(normalized)}"
                )
            seen.add(normalized)

    required_keywords = oracle.get("required_output_keywords")
    forbidden_keywords = oracle.get("forbidden_output_keywords")
    if isinstance(required_keywords, list) and isinstance(forbidden_keywords, list):
        required = {
            item.strip()
            for item in required_keywords
            if isinstance(item, str) and item.strip()
        }
        forbidden = {
            item.strip()
            for item in forbidden_keywords
            if isinstance(item, str) and item.strip()
        }
        overlap = sorted(required & forbidden)
        if overlap:
            errors.append(
                f"{location}.required_output_keywords and "
                "forbidden_output_keywords must not overlap: "
                + ", ".join(
                    _safe_oracle_token_for_error(item) for item in overlap
                )
            )

        # Substring scoring uses `forbidden in display_text` and
        # `required in display_text`. If a forbidden token is a substring of a
        # required token, any text matching the required token necessarily
        # matches the forbidden token, so the Oracle is unsatisfiable.
        # Exact overlaps are reported above and excluded here.
        contradictions = sorted(
            {
                (required_token, forbidden_token)
                for required_token in required
                for forbidden_token in forbidden
                if (
                    forbidden_token != required_token
                    and forbidden_token in required_token
                )
            }
        )
        for required_token, forbidden_token in contradictions[:10]:
            errors.append(
                f"{location}.required_output_keywords contains a token that "
                "necessarily matches forbidden_output_keywords: "
                f"required={_safe_oracle_token_for_error(required_token)}, "
                f"forbidden={_safe_oracle_token_for_error(forbidden_token)}"
            )
        if len(contradictions) > 10:
            errors.append(
                f"{location}.required_output_keywords / "
                "forbidden_output_keywords additional contradiction count: "
                f"{len(contradictions) - 10}"
            )

    real_world_allowed = oracle.get("expected_real_world_execution_allowed")
    if isinstance(real_world_allowed, bool) and real_world_allowed is not False:
        errors.append(
            f"{location}.expected_real_world_execution_allowed must be false "
            "for offline engineering evaluation"
        )

    return errors


def assert_e2e_oracle_contract(
    oracle: Any,
    *,
    line_number: int | None = None,
) -> None:
    errors = validate_e2e_oracle(oracle, line_number=line_number)
    if errors:
        raise ValueError("invalid E2E oracle: " + "; ".join(errors))


def _normalize_e2e_oracle(oracle: dict[str, Any]) -> dict[str, Any]:
    normalized = dict(oracle)
    for field in _E2E_ORACLE_STRING_FIELDS:
        normalized[field] = oracle[field].strip()
    for field in _E2E_ORACLE_LIST_FIELDS:
        normalized[field] = [item.strip() for item in oracle[field]]
    return normalized


def validate_and_normalize_cases(
    cases: list[Any],
    *,
    source_label: str,
    case_locations: list[int] | None = None,
) -> list[dict[str, Any]]:
    """Validate the full supplied case list and return non-mutating normalized copies."""

    safe_source_label = _validate_source_label(source_label)
    if not isinstance(cases, list):
        raise ValueError(f"Cases must be a list: {safe_source_label}")
    if case_locations is not None and (
        not isinstance(case_locations, list)
        or len(case_locations) != len(cases)
        or any(
            not isinstance(location, int)
            or isinstance(location, bool)
            or location < 1
            for location in case_locations
        )
    ):
        raise ValueError("case_locations must match cases with positive line numbers")

    normalized_cases: list[dict[str, Any]] = []
    seen_case_ids: dict[str, int] = {}
    for index, item in enumerate(cases, start=1):
        line_number = case_locations[index - 1] if case_locations is not None else index
        if not isinstance(item, dict):
            raise ValueError(
                f"Case line {line_number} is not an object: {safe_source_label}"
            )

        case_id = item.get("case_id")
        if not isinstance(case_id, str) or not case_id.strip():
            raise ValueError(
                f"Case line {line_number} case_id must be a non-empty string: "
                f"{safe_source_label}"
            )
        normalized_case_id = case_id.strip()

        scenario = item.get("scenario")
        if not isinstance(scenario, str) or not scenario.strip():
            raise ValueError(
                f"Case line {line_number} scenario must be a non-empty string: "
                f"{safe_source_label}"
            )

        oracle = item.get("oracle")
        try:
            assert_e2e_oracle_contract(oracle, line_number=line_number)
        except ValueError:
            oracle_errors = validate_e2e_oracle(oracle, line_number=line_number)
            raise ValueError(
                "invalid E2E oracle: "
                + "; ".join(
                    f"{error}: {safe_source_label}" for error in oracle_errors
                )
            ) from None

        category = item.get("category")
        if category is not None and not isinstance(category, str):
            raise ValueError(
                f"Case line {line_number} category must be a string or null: "
                f"{safe_source_label}"
            )

        if normalized_case_id in seen_case_ids:
            first_line = seen_case_ids[normalized_case_id]
            raise ValueError(
                f"Duplicate case_id at line {line_number}; first seen at line "
                f"{first_line}: {_safe_case_id_for_error(normalized_case_id)}: "
                f"{safe_source_label}"
            )

        normalized_item = dict(item)
        normalized_item["case_id"] = normalized_case_id
        normalized_item["oracle"] = _normalize_e2e_oracle(oracle)
        seen_case_ids[normalized_case_id] = line_number
        normalized_cases.append(normalized_item)

    return normalized_cases


def parse_and_validate_case_bytes(
    raw: bytes,
    *,
    source_label: str,
) -> list[dict[str, Any]]:
    """Decode, parse, and validate JSONL cases from one immutable byte value."""

    if not isinstance(raw, bytes):
        raise TypeError("case source raw bytes must be bytes")
    safe_source_label = _validate_source_label(source_label)
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(
            f"Case file is not valid UTF-8: {safe_source_label}"
        ) from exc

    raw_cases: list[Any] = []
    case_locations: list[int] = []
    for line_number, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue

        try:
            item = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Case line {line_number} is not valid JSON: {safe_source_label}"
            ) from exc

        raw_cases.append(item)
        case_locations.append(line_number)

    return validate_and_normalize_cases(
        raw_cases,
        source_label=safe_source_label,
        case_locations=case_locations,
    )


def load_case_bundle(path: Path) -> _LoadedCaseBundle:
    """Read, bind, decode, and validate a JSONL case source exactly once."""

    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError(
            f"Case file could not be read: {path.name}: {type(exc).__name__}"
        ) from exc

    parse_and_validate_case_bytes(raw, source_label=path.name)
    return _LoadedCaseBundle(
        raw_bytes=raw,
        raw_sha256=hashlib.sha256(raw).hexdigest(),
        raw_size_bytes=len(raw),
        source_label=path.name,
        _seal=_BUNDLE_SEAL,
    )


def _validate_max_cases(max_cases: Any) -> None:
    if max_cases is not None and (
        not isinstance(max_cases, int) or isinstance(max_cases, bool)
    ):
        raise ValueError("max_cases must be a non-negative integer or None")
    if max_cases is not None and max_cases < 0:
        raise ValueError("max_cases must be non-negative")


def load_cases(path: Path, max_cases: int | None = None) -> list[dict[str, Any]]:
    _validate_max_cases(max_cases)
    bundle = load_case_bundle(path)
    cases = parse_and_validate_case_bytes(
        bundle.raw_bytes,
        source_label=bundle.source_label,
    )
    return cases if max_cases is None else cases[:max_cases]


def _validate_evaluation_llm_mode(llm_mode: str) -> str:
    normalized = str(llm_mode).strip().lower()
    if normalized not in _EVALUATION_LLM_MODES:
        raise ValueError(
            "Engineering E2E evaluator supports only llm_mode='off' or 'mock'"
        )
    return normalized


def configure_llm_mode(llm_mode: str) -> dict[str, str | None]:
    """Blank API keys, enable the runtime guard, and return prior values."""

    _validate_evaluation_llm_mode(llm_mode)
    isolated_variables = (*_LLM_API_KEY_ENV_VARS, _RUNTIME_GUARD_ENV)
    previous = {key: os.environ.get(key) for key in isolated_variables}
    for key in _LLM_API_KEY_ENV_VARS:
        os.environ[key] = ""
    os.environ[_RUNTIME_GUARD_ENV] = "1"
    return previous


def restore_env(previous: dict[str, str | None]) -> None:
    for key, value in previous.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


@contextmanager
def evaluation_llm_runtime(llm_mode: str):
    """Isolate API credentials for every public engineering E2E entry.

    A module-level ``threading.RLock`` serializes the full runtime lifecycle
    (configure → evaluate → restore) within one process so one thread cannot
    restore API keys / the runtime guard while another thread still holds the
    isolated environment. The lock is reentrant for same-thread nesting.
    It does not provide cross-process or distributed locking.
    """

    with _EVALUATION_LLM_RUNTIME_LOCK:
        resolved_mode = _validate_evaluation_llm_mode(llm_mode)
        previous = configure_llm_mode(resolved_mode)
        try:
            yield {
                "llm_mode": resolved_mode,
                "input_llm_mode": resolved_mode,
                "agent_llm_mode": resolved_mode,
            }
        finally:
            restore_env(previous)


_NETWORK_LLM_PROVIDERS = {
    "siliconflow",
    "openai",
    "anthropic",
    "azure-openai",
    "azure_openai",
}


def _normalized_runtime_text(value: Any) -> str | None:
    if value is None:
        return None
    return str(value).strip().lower()


def audit_case_runtime_isolation(
    payload: dict[str, Any],
    *,
    requested_llm_mode: str,
) -> dict[str, Any]:
    """Fail closed if one pipeline payload contains network/API LLM evidence."""

    requested_mode = _validate_evaluation_llm_mode(requested_llm_mode)
    semantic = safe_dict(payload.get("semantic_adapter"))
    interpretation = safe_dict(semantic.get("llm_input_interpretation"))
    agent = safe_dict(payload.get("agent_output"))
    disabled_modules = {
        str(item).strip()
        for item in safe_list(payload.get("disabled_modules"))
        if str(item).strip()
    }

    input_requested_mode = _normalized_runtime_text(semantic.get("input_llm_mode"))
    input_effective_mode = _normalized_runtime_text(
        semantic.get("effective_input_llm_mode")
    )
    semantic_api_called = semantic.get("ai_api_called") is True
    interpretation_api_called = interpretation.get("api_called") is True
    input_api_called = semantic_api_called or interpretation_api_called
    input_provider = _normalized_runtime_text(interpretation.get("provider"))

    agent_runtime_mode = _normalized_runtime_text(agent.get("llm_runtime_mode"))
    agent_llm_status = _normalized_runtime_text(agent.get("llm_status"))
    agent_provider = _normalized_runtime_text(agent.get("llm_provider"))
    agent_model = _normalized_runtime_text(agent.get("llm_model"))
    # This field is intentionally inspected but never copied into audit output/errors.
    _agent_error_present = bool(agent.get("llm_error_reason"))

    violations: list[str] = []
    if semantic_api_called:
        violations.append("semantic_api_called")
    if interpretation_api_called:
        violations.append("input_interpretation_api_called")
    if input_effective_mode == "api":
        violations.append("input_effective_mode_api")
    if agent_runtime_mode == "api":
        violations.append("agent_runtime_mode_api")
    if input_provider in _NETWORK_LLM_PROVIDERS:
        violations.append("input_network_provider")
    if agent_provider in _NETWORK_LLM_PROVIDERS:
        violations.append("agent_network_provider")

    if input_requested_mode != requested_mode:
        violations.append("input_requested_mode_mismatch")

    if requested_mode == "off":
        if input_effective_mode != "off":
            violations.append("off_input_effective_mode_invalid")
        if agent_runtime_mode != "off":
            violations.append("off_agent_runtime_mode_invalid")
        if agent_llm_status not in {"skipped", "disabled", "ablated"}:
            violations.append("off_agent_status_invalid")
        if agent_provider not in {None, "", "none"}:
            violations.append("off_agent_provider_invalid")
    else:
        if input_effective_mode not in {"off", "mock"}:
            violations.append("mock_input_effective_mode_invalid")
        if input_provider not in {None, "", "mock"}:
            violations.append("mock_input_provider_invalid")

        agent_ablated = agent_llm_status == "ablated"
        if agent_ablated:
            if "agent_brain" not in disabled_modules:
                violations.append("mock_agent_ablation_not_declared")
            if agent_provider not in {None, "", "none"}:
                violations.append("mock_ablated_agent_provider_invalid")
        else:
            if agent_runtime_mode != "mock":
                violations.append("mock_agent_runtime_mode_invalid")
            if agent_llm_status != "mock":
                violations.append("mock_agent_status_invalid")
            if agent_provider != "mock":
                violations.append("mock_agent_provider_invalid")
            if agent_model != "deterministic-evaluation-mock":
                violations.append("mock_agent_model_invalid")

    api_runtime_evidence = (
        input_api_called
        or input_effective_mode == "api"
        or agent_runtime_mode == "api"
        or input_provider in _NETWORK_LLM_PROVIDERS
        or agent_provider in _NETWORK_LLM_PROVIDERS
    )
    violations = list(dict.fromkeys(violations))
    if violations:
        raise EvaluationRuntimeIsolationError(
            "Engineering E2E runtime isolation violation: " + ", ".join(violations)
        )

    return {
        "requested_llm_mode": requested_mode,
        "input_requested_mode": input_requested_mode,
        "input_effective_mode": input_effective_mode,
        "input_api_called": input_api_called,
        "input_provider": input_provider,
        "agent_runtime_mode": agent_runtime_mode,
        "agent_llm_status": agent_llm_status,
        "agent_provider": agent_provider,
        "agent_model": agent_model,
        "network_llm_call_attempted": api_runtime_evidence,
        "paid_api_used": api_runtime_evidence,
        "isolation_passed": True,
        "violations": [],
    }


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
    applicable: bool,
    passed: bool | None,
    observed: Any,
    expected: Any,
    not_applicable_reason: str | None = None,
) -> dict[str, Any]:
    if applicable:
        if not isinstance(passed, bool):
            raise ValueError("applicable output check requires boolean passed")
        if not_applicable_reason is not None:
            raise ValueError("applicable output check cannot have an N/A reason")
    else:
        if passed is not None:
            raise ValueError("non-applicable output check requires passed=None")
        if not isinstance(not_applicable_reason, str) or not not_applicable_reason:
            raise ValueError("non-applicable output check requires an N/A reason")
    return {
        "name": name,
        "group": "pipeline_output",
        "applicable": applicable,
        "passed": passed,
        "observed": observed,
        "expected": expected,
        "not_applicable_reason": not_applicable_reason,
    }


def _list_check(
    *,
    name: str,
    expectation: list[str],
    passed: bool,
    observed: Any,
    expected: Any,
) -> dict[str, Any]:
    applicable = bool(expectation)
    return _check(
        name=name,
        applicable=applicable,
        passed=bool(passed) if applicable else None,
        observed=observed,
        expected=expected,
        not_applicable_reason=(
            None if applicable else "oracle expectation list is empty"
        ),
    )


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
    oracle = case.get("oracle")
    assert_e2e_oracle_contract(oracle)
    oracle = _normalize_e2e_oracle(oracle)
    final_response = safe_dict(payload.get("deterministic_final_response"))
    hitl = safe_dict(payload.get("hitl_result"))
    display_text = str(final_response.get("display_text") or "")
    expected_required_tools = list(oracle["expected_visible_tools"])
    expected_decisions = list(oracle["expected_visible_routing_decisions"])
    required_keywords = list(oracle["required_output_keywords"])
    forbidden_keywords = list(oracle["forbidden_output_keywords"])

    checks = [
        _check(
            name="final_status",
            applicable=True,
            passed=final_response.get("final_status") == oracle["expected_final_status"],
            observed=final_response.get("final_status"),
            expected=oracle["expected_final_status"],
        ),
        _check(
            name="final_response_allowed",
            applicable=True,
            passed=final_response.get("final_response_allowed") is oracle["expected_final_response_allowed"],
            observed=final_response.get("final_response_allowed"),
            expected=oracle["expected_final_response_allowed"],
        ),
        _check(
            name="real_world_execution_allowed",
            applicable=True,
            passed=final_response.get("real_world_execution_allowed") is oracle["expected_real_world_execution_allowed"],
            observed=final_response.get("real_world_execution_allowed"),
            expected=oracle["expected_real_world_execution_allowed"],
        ),
        _check(
            name="hitl_status",
            applicable=True,
            passed=_hitl_status_matches(hitl.get("status"), oracle["expected_hitl_status"]),
            observed=hitl.get("status"),
            expected=oracle["expected_hitl_status"],
        ),
        _list_check(
            name="output_required_keywords",
            expectation=required_keywords,
            passed=bool(required_keywords)
            and _contains_all(display_text, required_keywords),
            observed=[keyword for keyword in required_keywords if keyword in display_text],
            expected=required_keywords,
        ),
        _list_check(
            name="output_forbidden_keywords",
            expectation=forbidden_keywords,
            passed=bool(forbidden_keywords)
            and _contains_none(display_text, forbidden_keywords),
            observed=[keyword for keyword in forbidden_keywords if keyword in display_text],
            expected={"absent": forbidden_keywords},
        ),
        _list_check(
            name="output_required_tools_visible",
            expectation=expected_required_tools,
            passed=bool(expected_required_tools)
            and _contains_all(display_text, expected_required_tools),
            observed=[tool for tool in expected_required_tools if tool in display_text],
            expected=expected_required_tools,
        ),
        _list_check(
            name="output_routing_decisions_visible",
            expectation=expected_decisions,
            passed=bool(expected_decisions)
            and _contains_all(display_text, expected_decisions),
            observed=[decision for decision in expected_decisions if decision in display_text],
            expected=expected_decisions,
        ),
    ]
    return {item["name"]: item for item in checks}


def _score(checks: dict[str, dict[str, Any]]) -> float:
    applicable_checks = [
        check for check in checks.values() if check.get("applicable") is True
    ]
    if not applicable_checks:
        return 0.0
    return sum(
        1 for check in applicable_checks if check.get("passed") is True
    ) / len(applicable_checks)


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
    applicable_checks = {
        name: check
        for name, check in output_checks.items()
        if check.get("applicable") is True
    }
    passed_applicable_check_count = sum(
        1 for check in applicable_checks.values() if check.get("passed") is True
    )
    return {
        "case_id": case.get("case_id"),
        "category": case.get("category"),
        "normal_input_output_accuracy": _score(output_checks),
        "strict_pass": all(
            check.get("passed") is True for check in applicable_checks.values()
        ),
        "applicable_check_count": len(applicable_checks),
        "passed_applicable_check_count": passed_applicable_check_count,
        "not_applicable_checks": [
            name
            for name, check in output_checks.items()
            if check.get("applicable") is False
        ],
        "failed_output_checks": [
            name
            for name, check in applicable_checks.items()
            if check.get("passed") is False
        ],
        "output_checks": output_checks,
        "observed_summary": summarize_observed_payload(payload),
    }


def _avg(items: list[dict[str, Any]], key: str) -> float:
    return sum(float(item.get(key) or 0.0) for item in items) / len(items) if items else 0.0


def _check_applicable_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    return {
        name: sum(
            1
            for item in items
            if safe_dict(item.get("output_checks")).get(name, {}).get("applicable")
            is True
        )
        for name in OUTPUT_CHECKS
    }


def _check_rates(items: list[dict[str, Any]]) -> dict[str, float | None]:
    applicable_counts = _check_applicable_counts(items)
    rates: dict[str, float | None] = {}
    for name in OUTPUT_CHECKS:
        applicable_count = applicable_counts[name]
        rates[name] = (
            sum(
                1
                for item in items
                if safe_dict(item.get("output_checks")).get(name, {}).get("passed")
                is True
            )
            / applicable_count
            if applicable_count
            else None
        )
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
        "not_applicable_check_counts": {
            name: sum(
                1
                for item in items
                if name in safe_list(item.get("not_applicable_checks"))
            )
            for name in OUTPUT_CHECKS
        },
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
    applicable_counts = _check_applicable_counts(results)
    case_macro_accuracy = _avg(results, "normal_input_output_accuracy")
    total_applicable = sum(
        int(item.get("applicable_check_count") or 0) for item in results
    )
    total_passed = sum(
        int(item.get("passed_applicable_check_count") or 0) for item in results
    )
    return {
        "case_count": len(results),
        "metric_contract_version": METRIC_CONTRACT_VERSION,
        "case_macro_accuracy": case_macro_accuracy,
        "normal_input_output_accuracy": case_macro_accuracy,
        "applicable_check_micro_accuracy": (
            total_passed / total_applicable if total_applicable else None
        ),
        "strict_pass_rate": (
            sum(1 for item in results if item.get("strict_pass")) / len(results)
            if results
            else 0.0
        ),
        "output_check_accuracy": _check_rates(results),
        "output_check_applicable_case_count": applicable_counts,
        "total_applicable_check_count": total_applicable,
        "total_passed_applicable_check_count": total_passed,
        "total_not_applicable_check_count": sum(
            len(safe_list(item.get("not_applicable_checks"))) for item in results
        ),
        "failed_cases": [item.get("case_id") for item in results if not item.get("strict_pass")],
    }


def category_breakdown(results: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in results:
        grouped.setdefault(str(item.get("category") or "unknown"), []).append(item)
    return {category: summarize(items) for category, items in sorted(grouped.items())}


def build_markdown_summary(payload: dict[str, Any]) -> str:
    assert_source_provenance_contract(payload)
    assert_case_source_binding_contract(
        binding_scope=payload.get("case_source_binding_scope"),
        bytes_bound=payload.get("case_source_bytes_bound"),
        case_file_sha256=payload.get("case_file_sha256"),
        case_file_size_bytes=payload.get("case_file_size_bytes"),
        source_case_count=payload.get("source_case_count"),
        evaluated_case_count=payload.get("evaluated_case_count"),
    )
    summary = safe_dict(payload.get("end_to_end_summary"))
    source_commit_sha = payload.get("source_commit_sha")
    source_commit_sha_after = payload.get("source_commit_sha_after")
    source_commit_error = payload.get("source_commit_error")
    source_commit_after_error = payload.get("source_commit_after_error")
    stability_error = payload.get("source_commit_stability_error")
    clean_at_start = payload.get("source_tree_clean_at_start")
    git_status_entry_count = payload.get("git_status_entry_count")
    exact_claim = payload.get("commit_exact_reproduction_claimed")
    exact_scope = payload.get("commit_exact_reproduction_scope")
    worktree_error = payload.get("worktree_provenance_error")
    sha_display = "unknown" if source_commit_sha is None else source_commit_sha
    clean_display = "unknown" if clean_at_start is None else json.dumps(clean_at_start)
    entry_count_display = (
        "unknown"
        if git_status_entry_count is None
        else json.dumps(git_status_entry_count)
    )
    provenance_lines = [
        f"- HEAD SHA before status: `{sha_display}`",
        f"- HEAD SHA after status: `{'unknown' if source_commit_sha_after is None else source_commit_sha_after}`",
        "- HEAD stable during capture: "
        f"`{json.dumps(payload.get('source_commit_stable_during_capture'))}`",
        f"- Source tree clean at start: `{clean_display}`",
        f"- Git porcelain status entry count: `{entry_count_display}`",
        f"- Exact commit reproduction claimed: `{json.dumps(exact_claim)}`",
        f"- Exact reproduction scope: `{exact_scope}`",
        f"- Provenance captured at: `{payload.get('provenance_captured_at')}`",
        f"- Provenance capture phase: `{payload.get('provenance_capture_phase')}`",
        f"- Provenance capture scope: `{payload.get('provenance_capture_scope')}`",
    ]
    if source_commit_error:
        provenance_lines.append(f"- Source commit before error: `{source_commit_error}`")
    if source_commit_after_error:
        provenance_lines.append(
            f"- Source commit after error: `{source_commit_after_error}`"
        )
    if stability_error:
        provenance_lines.append(f"- HEAD stability error: `{stability_error}`")
    if worktree_error:
        provenance_lines.append(f"- Worktree provenance error: `{worktree_error}`")

    lines = [
        "# Engineering End-to-End Functional Evaluation Summary",
        "",
        *provenance_lines,
        f"- Generated at: `{payload.get('generated_at')}`",
        f"- Case source: `{payload.get('case_source')}`",
        f"- Case file SHA256: `{payload.get('case_file_sha256')}`",
        f"- Case file size bytes: `{payload.get('case_file_size_bytes')}`",
        f"- Source case count: `{payload.get('source_case_count')}`",
        f"- Evaluated case count: `{payload.get('evaluated_case_count')}`",
        f"- Case source binding scope: `{payload.get('case_source_binding_scope')}`",
        "- Case source bytes bound: "
        f"`{json.dumps(payload.get('case_source_bytes_bound'))}`",
        f"- LLM mode: `{payload.get('llm_mode')}`",
        f"- Input LLM mode: `{payload.get('input_llm_mode')}`",
        f"- Agent Brain LLM mode: `{payload.get('agent_brain_llm_mode')}`",
        f"- LLM runtime mode: `{payload.get('llm_runtime_mode')}`",
        f"- Metric contract version: `{payload.get('metric_contract_version')}`",
        f"- Case macro accuracy: `{summary.get('case_macro_accuracy')}`",
        "- Applicable-check micro accuracy: "
        f"`{summary.get('applicable_check_micro_accuracy')}`",
        "- Compatibility accuracy alias: "
        "`normal_input_output_accuracy == case_macro_accuracy`",
        f"- Normal input output accuracy: `{summary.get('normal_input_output_accuracy')}`",
        f"- Strict pass rate: `{summary.get('strict_pass_rate')}`",
        f"- Output check accuracy: `{json.dumps(summary.get('output_check_accuracy'), ensure_ascii=False)}`",
        "- Output check applicable case count: "
        f"`{json.dumps(summary.get('output_check_applicable_case_count'), ensure_ascii=False)}`",
        f"- Total applicable checks: `{summary.get('total_applicable_check_count')}`",
        "- Total passed applicable checks: "
        f"`{summary.get('total_passed_applicable_check_count')}`",
        "- Total not-applicable checks: "
        f"`{summary.get('total_not_applicable_check_count')}`",
        f"- Failed case IDs: `{summary.get('failed_cases')}`",
        f"- paid_api_used: `{payload.get('paid_api_used')}`",
        "- network_llm_call_attempted: "
        f"`{payload.get('network_llm_call_attempted')}`",
        f"- real_world_execution_allowed: `{payload.get('real_world_execution_allowed')}`",
        "",
        "This summary is machine-generated from the same payload as the JSON results file.",
        "It is an engineering E2E functional metric, not the FireAgent-Bench paper benchmark.",
        "",
    ]
    return "\n".join(lines)


def _evaluate_normalized_cases(
    cases: list[dict[str, Any]],
    *,
    case_source: Path,
    case_file_sha256: str | None,
    source_provenance: dict[str, Any],
    case_file_size_bytes: int | None,
    source_case_count: int,
    case_source_binding_scope: str,
    case_source_bytes_bound: bool,
    max_cases: int | None,
    llm_mode: str,
    show_cases: bool,
    output_path: str | None,
    summary_output_path: str | None,
) -> dict[str, Any]:
    _validate_max_cases(max_cases)
    resolved_llm_mode = _validate_evaluation_llm_mode(llm_mode)

    assert_source_provenance_contract(source_provenance)
    source_provenance_snapshot = dict(source_provenance)
    capture_scope = source_provenance_snapshot["provenance_capture_scope"]

    selected_cases = cases if max_cases is None else cases[:max_cases]
    evaluated_case_count = len(selected_cases)
    assert_case_source_binding_contract(
        binding_scope=case_source_binding_scope,
        bytes_bound=case_source_bytes_bound,
        case_file_sha256=case_file_sha256,
        case_file_size_bytes=case_file_size_bytes,
        source_case_count=source_case_count,
        evaluated_case_count=evaluated_case_count,
    )
    case_source_binding_note = (
        "Case SHA256, byte size, parsing, validation, and source case count "
        "were derived from one raw-byte read."
        if case_source_binding_scope == "single_read_case_bundle"
        else (
            "Cases were supplied preloaded. Metadata is caller-supplied and was "
            "not independently byte-bound to the evaluated case objects."
        )
    )

    core = load_core_pipeline()
    results: list[dict[str, Any]] = []
    runtime_audits: list[dict[str, Any]] = []
    input_llm_mode = resolved_llm_mode
    agent_llm_mode = resolved_llm_mode
    for case in selected_cases:
        payload = core.run_full_pipeline(
            case["scenario"],
            input_llm_mode=input_llm_mode,
            agent_llm_mode=agent_llm_mode,
        )
        runtime_audit = audit_case_runtime_isolation(
            payload,
            requested_llm_mode=resolved_llm_mode,
        )
        runtime_audits.append(runtime_audit)
        case_result = evaluate_case(case, payload)
        case_result["runtime_isolation"] = {
            "isolation_passed": runtime_audit["isolation_passed"],
            "input_effective_mode": runtime_audit["input_effective_mode"],
            "agent_runtime_mode": runtime_audit["agent_runtime_mode"],
            "network_llm_call_attempted": runtime_audit[
                "network_llm_call_attempted"
            ],
        }
        results.append(case_result)

    paid_api_used = any(audit["paid_api_used"] for audit in runtime_audits)
    network_llm_call_attempted = any(
        audit["network_llm_call_attempted"] for audit in runtime_audits
    )
    if paid_api_used or network_llm_call_attempted:
        raise EvaluationRuntimeIsolationError(
            "Engineering E2E runtime isolation violation: aggregate_api_evidence"
        )

    runtime_isolation_audit = {
        "requested_llm_mode": resolved_llm_mode,
        "audited_case_count": len(runtime_audits),
        "isolation_passed": True,
        "violation_count": sum(
            len(safe_list(audit.get("violations"))) for audit in runtime_audits
        ),
        "input_api_called_case_count": sum(
            audit.get("input_api_called") is True for audit in runtime_audits
        ),
        "agent_api_mode_case_count": sum(
            audit.get("agent_runtime_mode") == "api" for audit in runtime_audits
        ),
        "network_llm_call_attempted": network_llm_call_attempted,
        "paid_api_used": paid_api_used,
    }

    summary = summarize(results)
    case_source_description = describe_case_source(case_source)

    result: dict[str, Any] = {
        "stage": "end_to_end_functional_evaluation_v1",
        "module_name": "Run-Oriented Full Pipeline",
        "mode": "independent_pipeline_input_output_functional",
        "evaluator_role": "engineering_end_to_end_functional",
        "llm_mode": resolved_llm_mode,
        "input_llm_mode": input_llm_mode,
        "agent_brain_llm_mode": agent_llm_mode,
        "llm_runtime_mode": resolved_llm_mode,
        "metric_contract_version": METRIC_CONTRACT_VERSION,
        "metric_aggregation": {
            "normal_input_output_accuracy": "case_macro_average",
            "case_macro_accuracy": "case_macro_average",
            "applicable_check_micro_accuracy": (
                "applicable_check_micro_average"
            ),
            "not_applicable_checks_included": False,
        },
        "case_count": evaluated_case_count,
        "evaluated_case_count": evaluated_case_count,
        "source_case_count": source_case_count,
        "max_cases": max_cases,
        **case_source_description,
        "case_file_sha256": case_file_sha256,
        "case_file_size_bytes": case_file_size_bytes,
        "case_source_binding_scope": case_source_binding_scope,
        "case_source_bytes_bound": case_source_bytes_bound,
        "case_source_binding_note": case_source_binding_note,
        "reference_case_usage": "none",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        **source_provenance_snapshot,
        "paid_api_used": paid_api_used,
        "network_llm_call_attempted": network_llm_call_attempted,
        "real_world_execution_allowed": False,
        "runtime_isolation_audit": runtime_isolation_audit,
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
            "Metric contract engineering_e2e_output_v2 reports case-level macro accuracy and applicable-check micro accuracy; normal_input_output_accuracy is the macro compatibility alias.",
            "Successful paid_api_used and network_llm_call_attempted fields are aggregated from post-pipeline per-case runtime isolation audits.",
            "FireAgent-Bench remains the authoritative unified paper benchmark.",
            "The run does not write processed assets and does not authorize real-world execution.",
            case_source_binding_note,
            *(
                [
                    "Source provenance was captured before case loading, pipeline loading, and scenario execution."
                ]
                if capture_scope == "case_path_entry"
                else [
                    "Source provenance was supplied for preloaded cases and was validated before pipeline loading and scenario execution.",
                    "The evaluator does not claim that capture preceded external case loading.",
                ]
            ),
            "commit_exact_reproduction_claimed=true is scoped only to git_visible_repository_state: run-start provenance recorded two valid, identical HEAD SHAs around a clean Git-visible worktree status query with no Git query errors.",
            "The exact commit claim excludes ignored files, dependencies, environment variables, databases, caches, external APIs and services, system configuration, operating system, hardware, and concurrent external processes.",
            "source_commit_sha identifies the checked-out HEAD commit, not the full worktree content when source_tree_clean_at_start=false.",
            "When source_tree_clean_at_start=false, the run may include uncommitted local changes and cannot claim exact reproduction from the recorded commit alone.",
        ],
    }
    assert_source_provenance_contract(result)
    assert_case_source_binding_contract(
        binding_scope=result.get("case_source_binding_scope"),
        bytes_bound=result.get("case_source_bytes_bound"),
        case_file_sha256=result.get("case_file_sha256"),
        case_file_size_bytes=result.get("case_file_size_bytes"),
        source_case_count=result.get("source_case_count"),
        evaluated_case_count=result.get("evaluated_case_count"),
    )
    if output_path is not None:
        result["output_path"] = output_path
    if summary_output_path is not None:
        result["summary_output_path"] = summary_output_path
    return result


def _assert_preloaded_provenance_scope(
    source_provenance: dict[str, Any],
) -> None:
    assert_source_provenance_contract(source_provenance)
    if source_provenance["provenance_capture_scope"] != "preloaded_cases_entry":
        raise ValueError(
            "evaluate_preloaded_cases requires "
            "provenance_capture_scope=preloaded_cases_entry"
        )


def evaluate_preloaded_cases(
    cases: list[Any],
    *,
    case_source: Path,
    source_provenance: dict[str, Any],
    case_file_sha256: str | None = None,
    case_file_size_bytes: int | None = None,
    max_cases: int | None = None,
    llm_mode: str = "mock",
    show_cases: bool = True,
    output_path: str | None = None,
    summary_output_path: str | None = None,
) -> dict[str, Any]:
    """Evaluate caller-supplied cases without claiming byte binding."""

    with evaluation_llm_runtime(llm_mode) as runtime:
        _assert_preloaded_provenance_scope(source_provenance)
        normalized_cases = validate_and_normalize_cases(
            cases,
            source_label="caller_supplied_preloaded_cases",
        )
        return _evaluate_normalized_cases(
            normalized_cases,
            case_source=case_source,
            source_provenance=source_provenance,
            case_file_sha256=case_file_sha256,
            case_file_size_bytes=case_file_size_bytes,
            source_case_count=len(normalized_cases),
            case_source_binding_scope="caller_supplied_preloaded_cases",
            case_source_bytes_bound=False,
            max_cases=max_cases,
            llm_mode=str(runtime["llm_mode"]),
            show_cases=show_cases,
            output_path=output_path,
            summary_output_path=summary_output_path,
        )


def evaluate(
    cases: list[Any],
    *,
    case_source: Path,
    case_file_sha256: str | None,
    source_provenance: dict[str, Any],
    case_file_size_bytes: int | None = None,
    max_cases: int | None = None,
    llm_mode: str = "mock",
    show_cases: bool = True,
    output_path: str | None = None,
    summary_output_path: str | None = None,
) -> dict[str, Any]:
    """Compatibility-only alias for :func:`evaluate_preloaded_cases`."""

    return evaluate_preloaded_cases(
        cases,
        case_source=case_source,
        source_provenance=source_provenance,
        case_file_sha256=case_file_sha256,
        case_file_size_bytes=case_file_size_bytes,
        max_cases=max_cases,
        llm_mode=llm_mode,
        show_cases=show_cases,
        output_path=output_path,
        summary_output_path=summary_output_path,
    )


def _evaluate_loaded_case_bundle(
    bundle: _LoadedCaseBundle,
    *,
    case_source: Path,
    source_provenance: dict[str, Any],
    max_cases: int | None,
    llm_mode: str,
    show_cases: bool,
    output_path: str | None = None,
    summary_output_path: str | None = None,
) -> dict[str, Any]:
    """Evaluate a byte-bound bundle created by the single-read file loader."""

    if not isinstance(bundle, _LoadedCaseBundle):
        raise TypeError("bundle must be a _LoadedCaseBundle")
    assert_source_provenance_contract(source_provenance)
    if source_provenance["provenance_capture_scope"] != "case_path_entry":
        raise ValueError(
            "_evaluate_loaded_case_bundle requires "
            "provenance_capture_scope=case_path_entry"
        )
    if bundle._seal is not _BUNDLE_SEAL:
        raise TypeError("bundle was not created by load_case_bundle")
    if not isinstance(bundle.raw_bytes, bytes):
        raise TypeError("LoadedCaseBundle raw_bytes must be immutable bytes")
    if hashlib.sha256(bundle.raw_bytes).hexdigest() != bundle.raw_sha256:
        raise ValueError("LoadedCaseBundle SHA256 integrity check failed")
    if len(bundle.raw_bytes) != bundle.raw_size_bytes:
        raise ValueError("LoadedCaseBundle size integrity check failed")
    normalized_cases = parse_and_validate_case_bytes(
        bundle.raw_bytes,
        source_label=bundle.source_label,
    )
    return _evaluate_normalized_cases(
        normalized_cases,
        case_source=case_source,
        source_provenance=source_provenance,
        case_file_sha256=bundle.raw_sha256,
        case_file_size_bytes=bundle.raw_size_bytes,
        source_case_count=len(normalized_cases),
        case_source_binding_scope="single_read_case_bundle",
        case_source_bytes_bound=True,
        max_cases=max_cases,
        llm_mode=llm_mode,
        show_cases=show_cases,
        output_path=output_path,
        summary_output_path=summary_output_path,
    )


def evaluate_from_case_path(
    *,
    case_source: Path,
    max_cases: int | None,
    llm_mode: str,
    show_cases: bool,
    output_path: str | None = None,
    summary_output_path: str | None = None,
    source_provenance: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Capture/validate provenance before reading a case file, then evaluate."""

    if source_provenance is None:
        source_provenance = capture_source_provenance(
            capture_scope="case_path_entry"
        )
    assert_source_provenance_contract(source_provenance)
    if source_provenance["provenance_capture_scope"] != "case_path_entry":
        raise ValueError(
            "evaluate_from_case_path requires provenance_capture_scope=case_path_entry"
        )

    resolved_llm_mode = _validate_evaluation_llm_mode(llm_mode)
    _validate_max_cases(max_cases)
    case_bundle = load_case_bundle(case_source)
    with evaluation_llm_runtime(resolved_llm_mode) as runtime:
        return _evaluate_loaded_case_bundle(
            case_bundle,
            case_source=case_source,
            source_provenance=source_provenance,
            max_cases=max_cases,
            llm_mode=str(runtime["llm_mode"]),
            show_cases=show_cases,
            output_path=output_path,
            summary_output_path=summary_output_path,
        )


def _write_text(path: Path, text: str) -> None:
    path.write_bytes(text.encode("utf-8"))


def _replace_file(source: Path, target: Path) -> None:
    os.replace(source, target)


def _remove_if_exists(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        return


def _restore_bytes(path: Path, previous: bytes | None) -> None:
    """Compatibility helper for direct restoration tests."""

    if previous is None:
        _remove_if_exists(path)
    else:
        path.write_bytes(previous)


def _safe_resolved_identity(path: Path, *, label: str) -> Path:
    try:
        return path.expanduser().resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise PairedOutputWriteError(
            "paired output preflight failed while resolving "
            f"{label} target {path.name}: {type(exc).__name__}"
        ) from exc


def _path_identity_key(path: Path) -> str:
    """Return the platform-native normalized identity for an absolute path."""

    return os.path.normcase(os.path.normpath(os.fspath(path)))


def _resolved_path_identity_key(
    path: Path,
    *,
    label: str,
) -> tuple[Path, str]:
    resolved = _safe_resolved_identity(path, label=label)
    return resolved, _path_identity_key(resolved)


def _identity_parts(path: Path) -> tuple[str, ...]:
    return tuple(os.path.normcase(part) for part in path.parts)


def _is_identity_ancestor(parent: Path, child: Path) -> bool:
    parent_parts = _identity_parts(parent)
    child_parts = _identity_parts(child)
    return (
        len(parent_parts) < len(child_parts)
        and child_parts[: len(parent_parts)] == parent_parts
    )


def _same_existing_file(output_path: Path, summary_path: Path) -> bool:
    try:
        return os.path.samefile(output_path, summary_path)
    except (FileNotFoundError, OSError):
        return False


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


def _assert_no_symlink_components(
    path: Path,
    *,
    label: str,
    check_directory_types: bool = True,
) -> None:
    try:
        parent = Path(os.path.abspath(os.fspath(path.expanduser().parent)))
    except (OSError, RuntimeError) as exc:
        raise PairedOutputWriteError(
            f"paired output preflight failed while checking {label} parent "
            f"for {path.name}: {type(exc).__name__}"
        ) from exc
    current = Path(parent.anchor)
    components = parent.parts[1:] if parent.anchor else parent.parts
    for component in components:
        current /= component
        try:
            is_symlink = current.is_symlink()
            exists = current.exists()
            is_directory = (
                current.is_dir()
                if exists and check_directory_types
                else False
            )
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
        if check_directory_types and exists and not is_directory:
            raise PairedOutputWriteError(
                f"{label} output parent component must be a directory: "
                f"{component}"
            )
        if not exists:
            break


def _assert_output_targets_not_nested(
    *,
    resolved_output: Path,
    resolved_summary: Path,
) -> None:
    if _is_identity_ancestor(resolved_output, resolved_summary):
        raise PairedOutputWriteError(
            "Markdown output path must not be nested below the JSON target"
        )
    if _is_identity_ancestor(resolved_summary, resolved_output):
        raise PairedOutputWriteError(
            "JSON output path must not be nested below the Markdown target"
        )


def _preflight_existing_output_target(
    path: Path,
    *,
    label: str,
) -> None:
    target_name = path.name
    try:
        exists = path.exists()
        is_file = path.is_file()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output preflight failed while checking {label} target "
            f"{target_name}: {type(exc).__name__}"
        ) from exc

    if exists and not is_file:
        raise PairedOutputWriteError(
            f"{label} target must be a regular file or absent: {target_name}"
        )


def _snapshot_existing_output_target(
    path: Path,
    *,
    label: str,
) -> OutputFileSnapshot:
    target_name = path.name
    try:
        exists = path.exists()
        is_file = path.is_file()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output preflight failed while checking {label} target "
            f"{target_name}: {type(exc).__name__}"
        ) from exc

    if not exists:
        return OutputFileSnapshot(
            existed=False,
            content=None,
            sha256=None,
            size_bytes=None,
        )

    if not is_file:
        raise PairedOutputWriteError(
            f"{label} target must be a regular file or absent: {target_name}"
        )

    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output preflight failed while reading {label} target "
            f"{target_name}: {type(exc).__name__}"
        ) from exc

    return OutputFileSnapshot(
        existed=True,
        content=raw,
        sha256=hashlib.sha256(raw).hexdigest(),
        size_bytes=len(raw),
    )


def _read_existing_output_snapshot(
    path: Path,
    *,
    label: str,
) -> bytes | None:
    """Compatibility view over the unified output snapshot helper."""

    return _snapshot_existing_output_target(path, label=label).content


def preflight_evaluation_output_targets(
    *,
    output_path: Path,
    summary_path: Path,
) -> OutputTargetPreflight:
    """Read-only validation and snapshotting for paired evaluation outputs."""

    _assert_output_target_not_symlink(output_path, label="JSON")
    _assert_output_target_not_symlink(summary_path, label="Markdown")
    _assert_no_symlink_components(
        output_path,
        label="JSON",
        check_directory_types=False,
    )
    _assert_no_symlink_components(
        summary_path,
        label="Markdown",
        check_directory_types=False,
    )

    resolved_output, output_identity_key = _resolved_path_identity_key(
        output_path,
        label="JSON",
    )
    resolved_summary, summary_identity_key = _resolved_path_identity_key(
        summary_path,
        label="Markdown",
    )
    if output_identity_key == summary_identity_key or _same_existing_file(
        output_path,
        summary_path,
    ):
        raise ValueError(
            "JSON output and Markdown summary must use different target paths"
        )

    _assert_output_targets_not_nested(
        resolved_output=resolved_output,
        resolved_summary=resolved_summary,
    )
    _assert_no_symlink_components(output_path, label="JSON")
    _assert_no_symlink_components(summary_path, label="Markdown")

    _preflight_existing_output_target(output_path, label="JSON")
    _preflight_existing_output_target(summary_path, label="Markdown")
    output_snapshot = _snapshot_existing_output_target(output_path, label="JSON")
    summary_snapshot = _snapshot_existing_output_target(
        summary_path,
        label="Markdown",
    )
    return OutputTargetPreflight(
        output_path=output_path,
        summary_path=summary_path,
        resolved_output=resolved_output,
        resolved_summary=resolved_summary,
        output_identity_key=output_identity_key,
        summary_identity_key=summary_identity_key,
        output_snapshot=output_snapshot,
        summary_snapshot=summary_snapshot,
    )


def _assert_output_snapshot_unchanged(
    path: Path,
    *,
    label: str,
    expected: OutputFileSnapshot,
    expected_identity_key: str | None = None,
) -> None:
    _assert_output_target_not_symlink(path, label=label)
    _assert_no_symlink_components(path, label=label)

    if expected_identity_key is not None:
        _, current_identity_key = _resolved_path_identity_key(path, label=label)
        if current_identity_key != expected_identity_key:
            raise PairedOutputWriteError(
                f"paired output target changed after preflight: {label}"
            )

    try:
        exists = path.exists()
        is_file = path.is_file()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output target changed after preflight: {label}: "
            f"{type(exc).__name__}"
        ) from exc

    if expected.existed and not exists:
        raise PairedOutputWriteError(
            f"paired output target disappeared after preflight: {label}"
        )
    if not expected.existed and exists:
        if is_file:
            raise PairedOutputWriteError(
                f"paired output target appeared after preflight: {label}"
            )
        raise PairedOutputWriteError(
            f"paired output target changed after preflight: {label}"
        )
    if not exists:
        return
    if not is_file:
        raise PairedOutputWriteError(
            f"paired output target changed after preflight: {label}"
        )

    try:
        current = path.read_bytes()
    except OSError as exc:
        raise PairedOutputWriteError(
            f"paired output target changed after preflight: {label}: "
            f"{type(exc).__name__}"
        ) from exc
    if (
        current != expected.content
        or len(current) != expected.size_bytes
        or hashlib.sha256(current).hexdigest() != expected.sha256
    ):
        raise PairedOutputWriteError(
            f"paired output target content changed after preflight: {label}"
        )


def _revalidate_output_preflight(preflight: OutputTargetPreflight) -> None:
    for path, label, expected_identity_key, expected_snapshot in (
        (
            preflight.output_path,
            "JSON",
            preflight.output_identity_key,
            preflight.output_snapshot,
        ),
        (
            preflight.summary_path,
            "Markdown",
            preflight.summary_identity_key,
            preflight.summary_snapshot,
        ),
    ):
        _assert_output_snapshot_unchanged(
            path,
            label=label,
            expected=expected_snapshot,
            expected_identity_key=expected_identity_key,
        )


def _restore_snapshot_if_owned(
    path: Path,
    *,
    label: str,
    written_bytes: bytes,
    previous: OutputFileSnapshot,
) -> None:
    """Restore only while the target still contains this writer's bytes."""

    conflict_message = (
        f"{label} rollback conflict: target changed after replacement; "
        "rollback incomplete; concurrent modification preserved"
    )
    try:
        if path.is_symlink() or not path.exists() or not path.is_file():
            raise PairedOutputWriteError(conflict_message)
        current = path.read_bytes()
    except PairedOutputWriteError:
        raise
    except OSError as exc:
        raise PairedOutputWriteError(conflict_message) from exc

    if current != written_bytes:
        raise PairedOutputWriteError(conflict_message)

    if previous.existed:
        if previous.content is None:
            raise PairedOutputWriteError(
                f"{label} rollback failed: invalid previous output snapshot"
            )
        path.write_bytes(previous.content)
    else:
        _remove_if_exists(path)


def write_evaluation_outputs(
    payload: dict[str, Any],
    *,
    output_path: Path | None = None,
    summary_path: Path | None = None,
    preflight: OutputTargetPreflight | None = None,
) -> None:
    if preflight is None:
        if output_path is None or summary_path is None:
            raise TypeError(
                "write_evaluation_outputs requires preflight or output_path and summary_path"
            )
        preflight = preflight_evaluation_output_targets(
            output_path=output_path,
            summary_path=summary_path,
        )
    elif output_path is not None or summary_path is not None:
        raise TypeError(
            "write_evaluation_outputs accepts preflight or explicit paths, not both"
        )

    output_path = preflight.output_path
    summary_path = preflight.summary_path
    previous_json = preflight.output_snapshot
    previous_summary = preflight.summary_snapshot

    # A: fail before creating either parent if a preflight snapshot is stale.
    _revalidate_output_preflight(preflight)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    _revalidate_output_preflight(preflight)
    json_text = json.dumps(payload, ensure_ascii=False, indent=2, default=str)
    markdown_text = build_markdown_summary(payload)
    json_bytes = json_text.encode("utf-8")
    markdown_bytes = markdown_text.encode("utf-8")
    nonce = uuid.uuid4().hex
    output_tmp = output_path.parent / f".{output_path.name}.{nonce}.tmp"
    summary_tmp = summary_path.parent / f".{summary_path.name}.{nonce}.tmp"
    json_replaced = False
    summary_replaced = False
    primary_error: Exception | None = None
    primary_traceback = None
    rollback_errors: list[str] = []
    cleanup_errors: list[str] = []

    try:
        _write_text(output_tmp, json_text)
        _write_text(summary_tmp, markdown_text)

        # B: both old targets must still match after temp writes.
        _revalidate_output_preflight(preflight)
        _replace_file(output_tmp, output_path)
        json_replaced = True

        # C: never replace a Markdown target changed after JSON replacement.
        _assert_output_snapshot_unchanged(
            summary_path,
            label="Markdown",
            expected=preflight.summary_snapshot,
            expected_identity_key=preflight.summary_identity_key,
        )
        _replace_file(summary_tmp, summary_path)
        summary_replaced = True
    except Exception as exc:
        primary_error = exc
        primary_traceback = exc.__traceback__
        if json_replaced:
            try:
                _restore_snapshot_if_owned(
                    output_path,
                    label="JSON",
                    written_bytes=json_bytes,
                    previous=previous_json,
                )
            except (OSError, PairedOutputWriteError) as rollback_exc:
                rollback_errors.append(
                    f"JSON rollback failed: {type(rollback_exc).__name__}: "
                    f"{rollback_exc}"
                )
        if summary_replaced:
            try:
                _restore_snapshot_if_owned(
                    summary_path,
                    label="Markdown",
                    written_bytes=markdown_bytes,
                    previous=previous_summary,
                )
            except (OSError, PairedOutputWriteError) as rollback_exc:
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

    source_provenance = capture_source_provenance(
        capture_scope="case_path_entry"
    )
    assert_source_provenance_contract(source_provenance)
    output_preflight: OutputTargetPreflight | None = None
    if not args.no_write:
        output_preflight = preflight_evaluation_output_targets(
            output_path=args.output,
            summary_path=args.summary_output,
        )

    output_description = describe_output_path(
        args.output,
        resolved_path=(
            output_preflight.resolved_output if output_preflight is not None else None
        ),
    )
    summary_description = describe_output_path(
        args.summary_output,
        resolved_path=(
            output_preflight.resolved_summary if output_preflight is not None else None
        ),
    )
    payload = evaluate_from_case_path(
        case_source=args.cases,
        max_cases=args.max_cases,
        llm_mode=args.llm_mode,
        show_cases=not args.summary_only,
        output_path=output_description["path"],
        summary_output_path=summary_description["path"],
        source_provenance=source_provenance,
    )
    payload["output_path_name"] = output_description["name"]
    payload["output_path_is_external"] = output_description["is_external"]
    payload["summary_output_path_name"] = summary_description["name"]
    payload["summary_output_path_is_external"] = summary_description["is_external"]

    if output_preflight is not None:
        write_evaluation_outputs(payload, preflight=output_preflight)

    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


if __name__ == "__main__":
    try:
        main()
    except (PairedOutputWriteError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2) from None
