"""Formal-mode eligibility gate for resource experiments."""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass
from typing import Any


COMMON_LLM_API_KEY_ENV_VARS = (
    "OPENAI_API_KEY",
    "AZURE_OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GOOGLE_API_KEY",
    "GEMINI_API_KEY",
    "MISTRAL_API_KEY",
    "COHERE_API_KEY",
    "FIREWORKS_API_KEY",
    "TOGETHER_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
)


@dataclass(frozen=True)
class FormalGateResult:
    formal_mode: bool
    passed: bool
    formal_eligible: bool
    reasons: list[str]
    git_clean: bool
    behind_main: int | None
    resource_formal_eligible: bool
    mock_mode_used: bool
    default_mock_dynamic_allowed: bool
    runtime_asset_mutation_allowed: bool
    execution_class: str  # "development" | "formal"


class FormalExperimentBlockedError(RuntimeError):
    """Raised when a formal experiment fails the formal gate."""

    def __init__(self, result: FormalGateResult) -> None:
        self.result = result
        super().__init__(
            "formal experiment blocked: " + ", ".join(result.reasons or ["unknown"])
        )


def _get(obj: Any, name: str, default: Any = None) -> Any:
    if obj is None:
        return default
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _truthy(value: Any) -> bool:
    return bool(value) is True


def _mode(experiment: Any, name: str) -> str:
    return str(_get(experiment, name, "") or "").strip().lower()


def _api_key_available(env: dict[str, str] | None = None) -> bool:
    source = os.environ if env is None else env
    return any(str(source.get(name) or "").strip() for name in COMMON_LLM_API_KEY_ENV_VARS)


def evaluate_formal_experiment_gate(
    *,
    experiment: Any,
    resource_bundle: Any,
    git_clean: bool,
    behind_main: int | None,
) -> FormalGateResult:
    """Evaluate whether a resource experiment may run as a formal execution."""

    formal_mode = bool(_get(experiment, "formal_mode", False))
    config = _get(resource_bundle, "config")
    manifest = _get(resource_bundle, "manifest") or {}

    safety = _get(config, "safety")
    dynamic = _get(config, "dynamic_layer")
    knowledge = _get(config, "knowledge_layer")

    input_llm_mode = _mode(experiment, "input_llm_mode")
    agent_llm_mode = _mode(experiment, "agent_llm_mode")
    mock_mode_used = input_llm_mode == "mock" or agent_llm_mode == "mock"
    resource_formal_eligible = bool(_get(manifest, "formal_resource_eligible", False))
    default_mock_dynamic_allowed = bool(_get(dynamic, "allow_default_mock", False))
    runtime_asset_mutation_allowed = bool(
        _get(safety, "allow_runtime_asset_mutation", False)
    )

    if not formal_mode:
        return FormalGateResult(
            formal_mode=False,
            passed=True,
            formal_eligible=False,
            reasons=["development_mode"],
            git_clean=bool(git_clean),
            behind_main=behind_main,
            resource_formal_eligible=resource_formal_eligible,
            mock_mode_used=mock_mode_used,
            default_mock_dynamic_allowed=default_mock_dynamic_allowed,
            runtime_asset_mutation_allowed=runtime_asset_mutation_allowed,
            execution_class="development",
        )

    reasons: list[str] = []
    if not git_clean:
        reasons.append("git_dirty")
    if behind_main is None:
        reasons.append("git_behind_detection_failed")
    elif int(behind_main) != 0:
        reasons.append("git_behind_main")
    if not resource_formal_eligible:
        reasons.append("resource_not_formal_eligible")
    if _truthy(_get(safety, "allow_unreviewed_assets", False)):
        reasons.append("unreviewed_assets_allowed")
    if runtime_asset_mutation_allowed:
        reasons.append("runtime_asset_mutation_allowed")
    if default_mock_dynamic_allowed:
        reasons.append("default_mock_dynamic_allowed")
    if _get(knowledge, "require_triples", False) is not True:
        reasons.append("knowledge_triples_not_required")
    if input_llm_mode == "mock":
        reasons.append("input_llm_mock_mode")
    if agent_llm_mode == "mock":
        reasons.append("agent_llm_mock_mode")
    if "api" in {input_llm_mode, agent_llm_mode} and not _api_key_available():
        reasons.append("api_key_unavailable")

    passed = not reasons
    return FormalGateResult(
        formal_mode=True,
        passed=passed,
        formal_eligible=passed,
        reasons=reasons,
        git_clean=bool(git_clean),
        behind_main=behind_main,
        resource_formal_eligible=resource_formal_eligible,
        mock_mode_used=mock_mode_used,
        default_mock_dynamic_allowed=default_mock_dynamic_allowed,
        runtime_asset_mutation_allowed=runtime_asset_mutation_allowed,
        execution_class="formal",
    )


def enforce_formal_experiment_gate(
    *,
    experiment: Any,
    resource_bundle: Any,
    git_clean: bool,
    behind_main: int | None,
) -> FormalGateResult:
    """Evaluate the formal gate and raise when formal mode is blocked."""

    result = evaluate_formal_experiment_gate(
        experiment=experiment,
        resource_bundle=resource_bundle,
        git_clean=git_clean,
        behind_main=behind_main,
    )
    if result.formal_mode and not result.passed:
        raise FormalExperimentBlockedError(result)
    return result


def formal_gate_to_dict(result: FormalGateResult) -> dict[str, Any]:
    """Return a JSON-serializable formal_gate.json payload."""

    return asdict(result)

