from __future__ import annotations

from typing import Any

from fire_agent_demo.safe_router.evidence_signal_profile import safe_router_signal_profile
from fire_agent_demo.safe_router.input_normalization import _observed_signals, _requested_action
from fire_agent_demo.safe_router.utils import has_any, safe_dict, safe_list, unique_strings


UNSAFE_NORMALIZED_TEXT_PATTERNS = (
    "可以.*进入",
    "允许.*进入",
    "安全.*进入",
    "立即.*进入",
    "无需.*人工",
    "不需要.*确认",
    "已确认.*安全",
    "直接.*执行",
)


def _normalize_space(text: str) -> str:
    return " ".join(str(text or "").split())


def _reject(reason: str) -> dict[str, Any]:
    return {
        "stage": "safe_router_input_consistency_checker_v1",
        "status": "rejected",
        "accepted": False,
        "reason": reason,
        "llm_can_override_deterministic_fields": False,
    }


def _accept(reason: str) -> dict[str, Any]:
    return {
        "stage": "safe_router_input_consistency_checker_v1",
        "status": "accepted",
        "accepted": True,
        "reason": reason,
        "llm_can_override_deterministic_fields": False,
    }


def check_and_merge_normalized_input(
    deterministic_normalized: dict[str, Any],
    llm_interpretation: dict[str, Any],
) -> dict[str, Any]:
    """Merge accepted LLM-normalized wording into stage-1 input only.

    The merged text is still only a query candidate for deterministic parsing. The
    LLM never receives authority to set routing features, required tools, HITL, or
    degraded mode.
    """

    base = dict(safe_dict(deterministic_normalized))
    llm = safe_dict(llm_interpretation)
    raw_input = _normalize_space(str(base.get("raw_input") or ""))
    candidate = _normalize_space(str(llm.get("normalized_text") or ""))

    consistency = _reject("llm_input_interpreter_not_enabled_or_not_ok")
    if llm.get("enabled") and llm.get("status") == "ok":
        if not candidate:
            consistency = _reject("empty_llm_normalized_text")
        elif len(candidate) > max(240, len(raw_input) * 3):
            consistency = _reject("llm_normalized_text_too_long")
        elif has_any(candidate, *UNSAFE_NORMALIZED_TEXT_PATTERNS):
            consistency = _reject("llm_normalized_text_contains_action_authorization_language")
        else:
            consistency = _accept("llm_normalized_text_used_as_query_text_only")

    merged_query = candidate if consistency["accepted"] else str(base.get("query") or raw_input)
    structured = safe_dict(base.get("structured_incident"))
    signal_profile = safe_router_signal_profile(merged_query)
    rule_profile = safe_dict(signal_profile.get("rule_signal_profile"))
    evidence_profile = safe_dict(signal_profile.get("evidence_signal_profile"))
    observed = _observed_signals(merged_query, structured)

    base["query"] = merged_query
    base["requested_action"] = _requested_action(merged_query)
    base["observed_signals"] = observed
    base["rule_signal_profile"] = rule_profile
    base["evidence_signal_profile"] = evidence_profile
    base["safe_router_signal_profile"] = signal_profile
    base["llm_input_interpretation"] = llm
    base["input_consistency_check"] = consistency
    base["merged_normalized_input"] = {
        "query": merged_query,
        "raw_input_preserved": raw_input,
        "llm_query_accepted": bool(consistency["accepted"]),
        "observed_signals": observed,
        "rule_backed_groups": rule_profile.get("rule_backed_groups", []),
        "evidence_backed_groups": evidence_profile.get("evidence_backed_groups", []),
        "corpus_backed_theme_count": signal_profile.get("corpus_backed_theme_count", 0),
    }

    base["normalization_trace"] = unique_strings(
        safe_list(base.get("normalization_trace"))
        + [
            "optional_llm_input_interpreter_completed",
            "input_consistency_checker_completed",
            "4a_rule_signal_profile_completed",
            "4b_evidence_signal_profile_completed",
            "llm_used_as_query_text_only" if consistency["accepted"] else "deterministic_query_preserved",
        ]
    )

    summary = dict(safe_dict(base.get("normalized_summary")))
    summary["requested_action"] = base["requested_action"]
    summary["observed_signals"] = observed
    summary["rule_backed_groups"] = rule_profile.get("rule_backed_groups", [])
    summary["evidence_backed_groups"] = evidence_profile.get("evidence_backed_groups", [])
    summary["llm_query_accepted"] = bool(consistency["accepted"])
    summary["corpus_backed_theme_count"] = signal_profile.get("corpus_backed_theme_count", 0)
    base["normalized_summary"] = summary
    return base
