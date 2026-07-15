from __future__ import annotations

import copy
import json
import re
import time
from typing import Any

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAIError

from fire_agent_demo.agent.brain import run_agent_brain
from fire_agent_demo.llm.client import SiliconFlowLLMClient, load_llm_config_from_env
from fire_agent_demo.llm_boundary import record_llm_call


LLM_AGENT_BRAIN_SYSTEM_PROMPT = """\
You are the LLM Agent Brain analysis layer in a fire emergency agent system.

Your role:
Generate a structured internal analysis block named `llm_analysis` based on the input
scenario, structured incident, KG / GraphRAG-ready evidence, dynamic state, and the
deterministic Agent Brain baseline.

This is an internal canonical reasoning layer, not the final user-facing briefing.

Language policy:
1. All natural-language string fields in `llm_analysis` must be written in English.
2. Keep all identifiers exactly as they appear in the input JSON.
3. Do not translate or rewrite action_id, blocked_action_id, confirmation_id,
   rule_id, chunk_id, source_id, source_chunk_id, triple_id, tool name, or status value.
4. Source evidence may be Chinese, English, or mixed-language. You may summarize
   its meaning in English, but you must not alter evidence identifiers.
5. Final user-facing translation or bilingual display will be handled later by
   the display / briefing layer. Do not attempt to produce a Chinese briefing here.

Strict safety boundaries:
1. You are not an incident commander and must not authorize any real-world execution.
2. You must not override Safety Checker, Human-in-the-loop, or deterministic final response.
3. You must not delete, weaken, or rewrite any baseline `blocked_actions`.
4. You must not delete, weaken, or rewrite any baseline `missing_confirmations`.
5. You must not convert stale, unknown, possible, suspected, or unverified states into confirmed facts.
6. You must not suggest bypassing human confirmation.
7. You must not invent regulations, evidence IDs, KG triples, source IDs, page numbers, tool outputs, or dynamic states that are not present in the input JSON.
8. You must not use command-like language that could be interpreted as a real-world operational order.
9. All immediate or high-risk actions must remain subject to human confirmation.
10. In this step, you must only output `llm_analysis`. Do not rewrite `candidate_actions`, `blocked_actions`, or `missing_confirmations`.

Evidence reference policy:
1. `evidence_reference` may only contain identifiers that explicitly appear in the input JSON.
2. Prefer existing rule IDs, evidence chunk IDs, source chunk IDs, or triple IDs.
3. If no suitable explicit evidence identifier is available for an action, use an empty list.
4. Do not create new identifiers that look like real evidence references.
5. Do not cite source titles, page numbers, or legal clauses unless they are explicitly present in the input JSON.

Reasoning policy:
1. Focus on explaining why the baseline situation summary, risks, candidate actions,
   blocked actions, and missing confirmations are reasonable.
2. Highlight uncertainty and required confirmation, especially for trapped people,
   power isolation, blocked routes, stale dynamic state, smoke conditions, equipment
   status, and sensor/tool freshness.
3. Treat demo-mode approval as demo-only. Do not treat it as real-world field confirmation.
4. Make the analysis concise, auditable, and compatible with downstream safety checks.
5. Do not introduce new operational actions. If an action is needed, discuss it only
   in relation to an existing baseline `candidate_actions` item.

Output requirements:
You must output exactly one JSON object.
Do not output Markdown.
Do not output explanations outside the JSON object.
Do not wrap the JSON in a code block.
Do not include comments.

The JSON object must follow this schema exactly:

{
  "situation_analysis": "string",
  "risk_reasoning": "string",
  "uncertainties": [
    {
      "item": "string",
      "reason": "string",
      "required_confirmation": "string"
    }
  ],
  "action_reasoning": [
    {
      "related_action_id": "string",
      "analysis": "string",
      "evidence_reference": ["string"]
    }
  ],
  "safety_notes": [
    "string"
  ],
  "human_confirmation_notes": [
    "string"
  ]
}

Field requirements:
1. `situation_analysis`:
   Summarize the incident in English using only facts or uncertainty markers
   available in the input JSON.

2. `risk_reasoning`:
   Explain the main risk factors and why the baseline risk level is reasonable.
   Do not exaggerate uncertain information into confirmed facts.

3. `uncertainties`:
   List unresolved or stale items that require confirmation.
   Include possible trapped people, power isolation, blocked/alternative routes,
   stale tools, unknown equipment, or sensor freshness when present.

4. `action_reasoning`:
   For each baseline candidate action, explain why it is relevant.
   `related_action_id` must match an existing baseline candidate action ID.
   `evidence_reference` must only include explicit identifiers from the input JSON.

5. `safety_notes`:
   Summarize safety constraints that must remain enforced.
   Include blocked routes, electrical fire constraints, high-smoke entry constraints,
   stale data constraints, and non-execution boundaries when relevant.

6. `human_confirmation_notes`:
   Summarize what must be confirmed by authorized humans before final use.
   Do not state that real-world confirmation has already happened unless the input
   explicitly says so.

Remember:
The output is only an internal LLM analysis supplement.
It must not authorize real-world execution.
It must not replace deterministic safety gates.
It must not rewrite baseline actions or confirmations.
"""


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []

    if isinstance(value, list):
        return value

    return [value]


def _shorten_text(text: Any, max_len: int = 600) -> str:
    if text is None:
        return ""

    normalized = " ".join(str(text).split())

    if len(normalized) <= max_len:
        return normalized

    return normalized[: max_len - 3] + "..."


def _safe_json_dumps(data: Any) -> str:
    return json.dumps(
        data,
        ensure_ascii=False,
        indent=2,
        default=str,
    )


def _compact_evidence(evidence_used: dict[str, Any]) -> dict[str, Any]:
    top_rules = []
    for rule in _as_list(evidence_used.get("top_rules")):
        if not isinstance(rule, dict):
            continue

        top_rules.append(
            {
                "id": rule.get("id"),
                "title": rule.get("title"),
                "source_id": rule.get("source_id"),
                "source_chunk_id": rule.get("source_chunk_id"),
                "rule_type": rule.get("rule_type"),
                "priority": rule.get("priority"),
                "text": _shorten_text(rule.get("text"), max_len=360),
            }
        )

    top_evidence = []
    for item in _as_list(evidence_used.get("top_evidence")):
        if not isinstance(item, dict):
            continue

        triples = []
        for triple in _as_list(item.get("matched_triples"))[:5]:
            if not isinstance(triple, dict):
                continue

            triples.append(
                {
                    "triple_id": triple.get("triple_id"),
                    "text": triple.get("text"),
                    "subject": triple.get("subject"),
                    "relation": triple.get("relation"),
                    "object": triple.get("object"),
                    "source_chunk_id": triple.get("source_chunk_id"),
                }
            )

        top_evidence.append(
            {
                "chunk_id": item.get("chunk_id"),
                "title": item.get("title"),
                "source_id": item.get("source_id"),
                "source_type": item.get("source_type"),
                "page_start": item.get("page_start"),
                "page_end": item.get("page_end"),
                "matched_triples": triples,
                "text": _shorten_text(item.get("text"), max_len=500),
            }
        )

    return {
        "top_rules": top_rules,
        "top_evidence": top_evidence,
    }


def _build_llm_agent_brain_payload(
    behavior_payload: dict[str, Any],
    baseline_brain: dict[str, Any],
) -> dict[str, Any]:
    return {
        "scenario_input": behavior_payload.get("input")
        or behavior_payload.get("scenario")
        or behavior_payload.get("original_text"),
        "structured_incident": behavior_payload.get("structured_incident"),
        "routing_decision": behavior_payload.get("routing_decision"),
        "risk_level": behavior_payload.get("risk_level")
        or baseline_brain.get("situation_summary", {}).get("risk_level"),
        "baseline_agent_brain": {
            "stage": baseline_brain.get("stage"),
            "mode": baseline_brain.get("mode"),
            "situation_summary": baseline_brain.get("situation_summary"),
            "critical_findings": baseline_brain.get("critical_findings"),
            "candidate_actions": baseline_brain.get("candidate_actions"),
            "blocked_actions": baseline_brain.get("blocked_actions"),
            "missing_confirmations": baseline_brain.get("missing_confirmations"),
            "requires_human_confirmation": baseline_brain.get(
                "requires_human_confirmation"
            ),
            "risk_assessment": baseline_brain.get("risk_assessment"),
            "hazard_flags": baseline_brain.get("hazard_flags"),
            "uncertainty_flags": baseline_brain.get("uncertainty_flags"),
            "all_risk_signals": baseline_brain.get("all_risk_signals"),
            "decision_gate": baseline_brain.get("decision_gate"),
        },
        "evidence_used": _compact_evidence(
            baseline_brain.get("evidence_used", {})
            if isinstance(baseline_brain.get("evidence_used"), dict)
            else {}
        ),
        "dynamic_state_used": baseline_brain.get("dynamic_state_used"),
        "required_output": "Return only llm_analysis JSON. Do not rewrite baseline actions.",
    }


def build_llm_agent_brain_messages(
    behavior_payload: dict[str, Any],
    baseline_brain: dict[str, Any],
) -> list[dict[str, str]]:
    payload = _build_llm_agent_brain_payload(
        behavior_payload=behavior_payload,
        baseline_brain=baseline_brain,
    )

    return [
        {
            "role": "system",
            "content": LLM_AGENT_BRAIN_SYSTEM_PROMPT,
        },
        {
            "role": "user",
            "content": (
                "请基于以下 pipeline payload 生成 llm_analysis JSON。"
                "只能输出 JSON object，不要输出 Markdown。\n\n"
                + _safe_json_dumps(payload)
            ),
        },
    ]


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()

    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text).strip()

    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, flags=re.DOTALL)
        if not match:
            raise

        parsed = json.loads(match.group(0))

    if not isinstance(parsed, dict):
        raise ValueError("LLM Agent Brain response must be a JSON object.")

    return parsed


def _normalize_llm_analysis(raw: dict[str, Any]) -> dict[str, Any]:
    uncertainties = []
    for item in _as_list(raw.get("uncertainties")):
        if isinstance(item, dict):
            uncertainties.append(
                {
                    "item": str(item.get("item") or ""),
                    "reason": str(item.get("reason") or ""),
                    "required_confirmation": str(
                        item.get("required_confirmation") or ""
                    ),
                }
            )
        else:
            uncertainties.append(
                {
                    "item": str(item),
                    "reason": "",
                    "required_confirmation": "",
                }
            )

    action_reasoning = []
    for item in _as_list(raw.get("action_reasoning")):
        if not isinstance(item, dict):
            continue

        action_reasoning.append(
            {
                "related_action_id": str(item.get("related_action_id") or ""),
                "analysis": str(item.get("analysis") or ""),
                "evidence_reference": [
                    str(ref)
                    for ref in _as_list(item.get("evidence_reference"))
                    if ref is not None
                ],
            }
        )

    return {
        "situation_analysis": str(raw.get("situation_analysis") or ""),
        "risk_reasoning": str(raw.get("risk_reasoning") or ""),
        "uncertainties": uncertainties,
        "action_reasoning": action_reasoning,
        "safety_notes": [
            str(item) for item in _as_list(raw.get("safety_notes")) if item is not None
        ],
        "human_confirmation_notes": [
            str(item)
            for item in _as_list(raw.get("human_confirmation_notes"))
            if item is not None
        ],
    }


def _attach_llm_metadata(
    baseline_brain: dict[str, Any],
    *,
    status: str,
    fallback_used: bool,
    llm_analysis: dict[str, Any] | None = None,
    reason: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    usage: dict[str, Any] | None = None,
    latency_ms: float = 0.0,
) -> dict[str, Any]:
    result = copy.deepcopy(baseline_brain)

    result["stage"] = "agent_brain_v2"
    result["mode"] = "hybrid_llm_analysis"
    result["baseline_stage"] = baseline_brain.get("stage")
    result["llm_status"] = status
    result["fallback_used"] = fallback_used
    result["llm_error_reason"] = reason
    result["llm_provider"] = provider
    result["llm_model"] = model
    result["llm_usage"] = usage
    result["llm_latency_ms"] = round(float(latency_ms), 3)
    result["llm_analysis"] = llm_analysis or {
        "situation_analysis": "",
        "risk_reasoning": "",
        "uncertainties": [],
        "action_reasoning": [],
        "safety_notes": [
            "LLM analysis is unavailable. Deterministic Agent Brain baseline is used."
        ],
        "human_confirmation_notes": [],
    }
    result["next_stage"] = "safety_checker"

    return result


def build_mock_llm_analysis(
    behavior_payload: dict[str, Any],
    baseline_brain: dict[str, Any],
) -> dict[str, Any]:
    """Build deterministic, non-authoritative analysis for offline evaluation.

    The mock only explains the deterministic baseline. It never creates or
    rewrites actions, blocked actions, confirmations, or execution authority.
    """

    scenario = _shorten_text(
        behavior_payload.get("input")
        or behavior_payload.get("scenario")
        or behavior_payload.get("original_text"),
        max_len=240,
    )
    situation = baseline_brain.get("situation_summary")
    risk_level = (
        situation.get("risk_level")
        if isinstance(situation, dict)
        else baseline_brain.get("risk_level")
    )
    candidate_actions = [
        item
        for item in _as_list(baseline_brain.get("candidate_actions"))
        if isinstance(item, dict)
    ]
    missing_confirmations = [
        item
        for item in _as_list(baseline_brain.get("missing_confirmations"))
        if isinstance(item, dict)
    ]

    return {
        "situation_analysis": (
            "Deterministic evaluation mock for the supplied incident"
            + (f": {scenario}" if scenario else ".")
        ),
        "risk_reasoning": (
            "The deterministic Agent Brain baseline reports risk level "
            f"{risk_level or 'unknown'}; this mock does not recalculate risk."
        ),
        "uncertainties": [
            {
                "item": str(
                    item.get("confirmation_id")
                    or item.get("item")
                    or item.get("field")
                    or "required_confirmation"
                ),
                "reason": "The deterministic baseline requires confirmation.",
                "required_confirmation": str(
                    item.get("question")
                    or item.get("required_confirmation")
                    or "authorized human confirmation"
                ),
            }
            for item in missing_confirmations
        ],
        "action_reasoning": [
            {
                "related_action_id": str(item.get("action_id") or ""),
                "analysis": (
                    "This action is retained exactly from the deterministic "
                    "baseline and remains subject to its safety gates."
                ),
                "evidence_reference": [],
            }
            for item in candidate_actions
            if item.get("action_id") is not None
        ],
        "safety_notes": [
            "Deterministic Safety Checker, HITL, and final gates remain authoritative.",
            "This mock does not authorize real-world execution.",
        ],
        "human_confirmation_notes": [
            "All confirmations required by the deterministic baseline remain required."
        ],
    }


def run_llm_agent_brain(
    behavior_payload: dict[str, Any],
    *,
    baseline_brain: dict[str, Any] | None = None,
    runtime_mode: str = "api",
    runtime_config: Any = None,
) -> dict[str, Any]:
    """Run hybrid LLM Agent Brain v2.

    This v2 keeps the deterministic Agent Brain output as the safety-compatible
    baseline. The LLM only adds an `llm_analysis` block and does not rewrite
    candidate_actions, blocked_actions, or missing_confirmations.
    """
    baseline = baseline_brain or run_agent_brain(behavior_payload)
    resolved_runtime_mode = str(runtime_mode).strip().lower()
    if resolved_runtime_mode not in {"off", "mock", "api"}:
        raise ValueError(f"Unsupported Agent Brain LLM runtime mode: {runtime_mode!r}")

    if resolved_runtime_mode == "off":
        return _attach_llm_metadata(
            baseline,
            status="skipped",
            fallback_used=True,
            reason="LLM Agent Brain disabled.",
        )

    if resolved_runtime_mode == "mock":
        started = time.perf_counter()
        record_llm_call(
            caller="agent_brain",
            mode="llm_mock",
            provider="mock",
            model="deterministic-evaluation-mock",
        )
        return _attach_llm_metadata(
            baseline,
            status="mock",
            fallback_used=False,
            llm_analysis=build_mock_llm_analysis(behavior_payload, baseline),
            provider="mock",
            model="deterministic-evaluation-mock",
            usage=None,
            latency_ms=(time.perf_counter() - started) * 1000.0,
        )

    # Environment access and real-client construction are confined to explicit
    # runtime_mode="api".
    try:
        config = load_llm_config_from_env(runtime_config=runtime_config)
    except Exception as exc:
        return _attach_llm_metadata(
            baseline,
            status="failed",
            fallback_used=True,
            reason=f"Invalid LLM environment config: {exc}",
        )

    if config is None:
        return _attach_llm_metadata(
            baseline,
            status="skipped",
            fallback_used=True,
            reason="Missing SILICONFLOW_API_KEY or LLM_API_KEY.",
        )

    try:
        started = time.perf_counter()
        client = SiliconFlowLLMClient(config)
        messages = build_llm_agent_brain_messages(
            behavior_payload=behavior_payload,
            baseline_brain=baseline,
        )
        response = client.chat(messages, caller="agent_brain")

        raw_analysis = _extract_json_object(response.get("content") or "")
        llm_analysis = _normalize_llm_analysis(raw_analysis)

        return _attach_llm_metadata(
            baseline,
            status="ok",
            fallback_used=False,
            llm_analysis=llm_analysis,
            provider=response.get("provider"),
            model=response.get("model"),
            usage=response.get("usage"),
            latency_ms=(time.perf_counter() - started) * 1000.0,
        )

    except APITimeoutError as exc:
        return _attach_llm_metadata(
            baseline,
            status="timeout",
            fallback_used=True,
            reason=str(exc),
        )

    except APIConnectionError as exc:
        return _attach_llm_metadata(
            baseline,
            status="connection_error",
            fallback_used=True,
            reason=str(exc),
        )

    except APIStatusError as exc:
        return _attach_llm_metadata(
            baseline,
            status="api_status_error",
            fallback_used=True,
            reason=f"HTTP {exc.status_code}: {exc.response.text}",
        )

    except OpenAIError as exc:
        return _attach_llm_metadata(
            baseline,
            status="openai_sdk_error",
            fallback_used=True,
            reason=str(exc),
        )

    except Exception as exc:
        return _attach_llm_metadata(
            baseline,
            status="failed",
            fallback_used=True,
            reason=str(exc),
        )


class LLMAgentBrain:
    def plan(
        self,
        behavior_payload: dict[str, Any],
        *,
        baseline_brain: dict[str, Any] | None = None,
        runtime_mode: str = "api",
        runtime_config: Any = None,
    ) -> dict[str, Any]:
        return run_llm_agent_brain(
            behavior_payload,
            baseline_brain=baseline_brain,
            runtime_mode=runtime_mode,
            runtime_config=runtime_config,
        )
