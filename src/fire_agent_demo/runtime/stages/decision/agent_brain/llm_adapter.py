"""The repository's only model-backed decision boundary."""

from __future__ import annotations

import hashlib
import json
import time
from typing import Any

from fire_agent_demo.runtime.stages.decision.agent_brain.catalog import build_decision_envelope
from fire_agent_demo.runtime.stages.decision.agent_brain.service import run_agent_brain
from fire_agent_demo.runtime.stages.decision.agent_brain.merge import (
    deterministic_fallback,
    merge_validated_decision,
)
from fire_agent_demo.runtime.stages.decision.agent_brain.validator import (
    AgentDecisionValidationError,
    ValidatedAgentDecision,
    parse_and_validate_agent_decision,
    validate_agent_decision,
)
from fire_agent_demo.shared.llm.config import load_chat_model_config
from fire_agent_demo.shared.llm.contracts import ChatModelError, redact_sensitive_text
from fire_agent_demo.shared.llm.factory import create_chat_model_client
from fire_agent_demo.runtime.contracts.invariants import record_llm_call


LLM_AGENT_BRAIN_SYSTEM_PROMPT = """\
You are the constrained Agent Brain inside a fire-safety research system.

You receive a deterministic decision envelope. Select and prioritize only action_id
values in action_catalog, bind only allowlisted rule/evidence/state identifiers, and
surface bounded uncertainty. Include every mandatory_actions entry. Never select a
forbidden_action_ids entry. Never weaken requires_human_confirmation.

You do not control risk level, safety thresholds, blocked actions, human approval,
final release, persistence, or real-world execution. Do not output user-facing text,
final_response_allowed, real_world_execution_allowed, or any field outside the exact
schema below. Output one exact JSON object with no Markdown or surrounding text.

Required shape:
{
  "schema_version": "constrained-llm-agent-brain-v1",
  "situation_assessment": {
    "summary": "string",
    "risk_reasoning": "string",
    "key_findings": ["string"]
  },
  "selected_actions": [
    {
      "action_id": "ACT_...",
      "priority": 1,
      "reasoning": "string",
      "supporting_rule_ids": ["RULE_..."],
      "supporting_evidence_chunk_ids": ["CHK_..."],
      "supporting_state_ids": ["STATE_..."],
      "requires_human_confirmation": true
    }
  ],
  "additional_uncertainties": [
    {
      "uncertainty_type": "string",
      "description": "string",
      "required_confirmation_id": "CONFIRM_..."
    }
  ],
  "evidence_gaps": [{"topic": "string", "reason": "string"}],
  "global_reasoning_summary": "string"
}
"""


def build_llm_agent_brain_messages(
    *,
    decision_envelope: dict[str, Any],
) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": LLM_AGENT_BRAIN_SYSTEM_PROMPT},
        {
            "role": "user",
            "content": json.dumps(
                decision_envelope,
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            ),
        },
    ]


def canonical_messages_sha256(messages: list[dict[str, str]]) -> str:
    """Fingerprint the exact canonical messages handed to the transport."""

    encoded = json.dumps(
        messages,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_mock_llm_decision(envelope: dict[str, Any]) -> dict[str, Any]:
    """Produce a deterministic policy decision through the production schema."""

    catalog = [
        item
        for item in envelope.get("action_catalog", [])
        if isinstance(item, dict) and item.get("action_id")
    ]
    mandatory = set(str(item) for item in envelope.get("mandatory_actions", []))
    optional = sorted(
        (item for item in catalog if item["action_id"] not in mandatory),
        key=lambda item: str(item["action_id"]),
        reverse=True,
    )
    # Deliberately exercise selection: keep every mandatory action and a stable
    # alternating subset of optional catalog entries.
    selected_ids = set(mandatory)
    selected_ids.update(
        str(item["action_id"])
        for index, item in enumerate(optional)
        if index % 2 == 0
    )
    if catalog and not selected_ids:
        selected_ids.add(str(sorted(catalog, key=lambda item: item["action_id"])[0]["action_id"]))

    risk = envelope.get("risk_assessment")
    risk_level = risk.get("risk_level") if isinstance(risk, dict) else "unknown"
    allowed_rules = set(str(item) for item in envelope.get("allowed_rule_ids", []))
    allowed_evidence = set(
        str(item) for item in envelope.get("allowed_evidence_ids", [])
    )
    allowed_states = set(str(item) for item in envelope.get("allowed_state_ids", []))
    selected: list[dict[str, Any]] = []
    ordered_catalog = sorted(
        (item for item in catalog if str(item["action_id"]) in selected_ids),
        key=lambda item: (
            0 if str(item["action_id"]) in mandatory else 1,
            str(item["action_id"]),
        ),
    )
    for priority, item in enumerate(ordered_catalog, start=1):
        selected.append(
            {
                "action_id": str(item["action_id"]),
                "priority": priority,
                "reasoning": (
                    "Selected within the deterministic catalog because its "
                    "preconditions are present in the decision envelope."
                ),
                "supporting_rule_ids": sorted(
                    set(str(value) for value in item.get("supporting_rule_ids", []))
                    & allowed_rules
                ),
                "supporting_evidence_chunk_ids": sorted(
                    set(
                        str(value)
                        for value in item.get("supporting_evidence_chunk_ids", [])
                    )
                    & allowed_evidence
                ),
                "supporting_state_ids": sorted(
                    set(str(value) for value in item.get("supporting_state_ids", []))
                    & allowed_states
                ),
                "requires_human_confirmation": bool(
                    item.get("requires_human_confirmation")
                ),
            }
        )

    confirmations = [
        str(item)
        for item in envelope.get("mandatory_confirmation_ids", [])
        if item
    ]
    uncertainties = []
    if confirmations:
        uncertainties.append(
            {
                "uncertainty_type": "human_confirmation_required",
                "description": (
                    "A deterministic confirmation remains unresolved and cannot "
                    "be inferred by the Agent Brain."
                ),
                "required_confirmation_id": confirmations[0],
            }
        )

    return {
        "schema_version": "constrained-llm-agent-brain-v1",
        "situation_assessment": {
            "summary": "Constrained assessment of the supplied incident envelope.",
            "risk_reasoning": (
                f"The deterministic risk assessment reports {risk_level}; the "
                "model does not recalculate or modify that level."
            ),
            "key_findings": [
                "Action authority is restricted to the deterministic catalog.",
                "Safety, HITL, and final release remain external deterministic gates.",
            ],
        },
        "selected_actions": selected,
        "additional_uncertainties": uncertainties,
        "evidence_gaps": [],
        "global_reasoning_summary": (
            "The selected subset is prioritized inside the deterministic safety "
            "envelope and retains all mandatory controls."
        ),
    }


def _successful_result(
    *,
    deterministic_brain: dict[str, Any],
    envelope: dict[str, Any],
    decision: ValidatedAgentDecision,
    status: str,
    adapter: str,
    provider: str,
    model: str,
    configuration_source: str,
    stream: bool,
    max_retries: int,
    usage: dict[str, Any] | None,
    latency_ms: float,
    provider_metadata: dict[str, Any] | None = None,
) -> dict[str, Any]:
    result = merge_validated_decision(
        deterministic_brain=deterministic_brain,
        envelope=envelope,
        decision=decision,
    )
    result.update(
        {
            "llm_status": status,
            "llm_adapter": adapter,
            "llm_provider": provider,
            "llm_model": model,
            "llm_configuration_source": configuration_source,
            "llm_stream": bool(stream),
            "llm_max_retries": int(max_retries),
            "llm_usage": usage,
            "llm_latency_ms": round(float(latency_ms), 3),
            "llm_provider_metadata": dict(provider_metadata or {}),
            "llm_decision": decision.payload,
            "next_stage": "safety_checker",
        }
    )
    return result


def run_llm_agent_brain(
    behavior_payload: dict[str, Any],
    *,
    baseline_brain: dict[str, Any] | None = None,
    runtime_mode: str = "api",
    runtime_config: Any = None,
) -> dict[str, Any]:
    """Select actions through a strict shared mock/API validation boundary."""

    baseline = baseline_brain or run_agent_brain(behavior_payload)
    envelope = build_decision_envelope(
        behavior_payload=behavior_payload,
        deterministic_brain=baseline,
    )
    mode = str(runtime_mode).strip().lower()
    if mode not in {"off", "mock", "api"}:
        raise ValueError(f"Unsupported Agent Brain LLM runtime mode: {runtime_mode!r}")

    if mode == "off":
        result = dict(baseline)
        result.update(
            {
                "stage": "constrained_agent_brain_v3",
                "decision_source": "deterministic",
                "action_catalog": envelope["action_catalog"],
                "decision_envelope": envelope,
                "llm_status": "skipped",
                "llm_validation_status": "not_run",
                "fallback_used": False,
                "llm_adapter": None,
                "llm_provider": None,
                "llm_model": None,
                "llm_configuration_source": "not_requested",
                "llm_stream": False,
                "llm_max_retries": 0,
                "llm_usage": None,
                "llm_latency_ms": 0.0,
                "real_world_execution_allowed": False,
            }
        )
        return result

    if mode == "mock":
        started = time.perf_counter()
        try:
            record_llm_call(
                caller="agent_brain",
                mode="llm_mock",
                adapter="mock",
                provider_id="mock",
                model="constrained-deterministic-mock-v1",
            )
            raw_decision = build_mock_llm_decision(envelope)
            decision = validate_agent_decision(raw_decision, envelope=envelope)
            return _successful_result(
                deterministic_brain=baseline,
                envelope=envelope,
                decision=decision,
                status="mock",
                adapter="mock",
                provider="mock",
                model="constrained-deterministic-mock-v1",
                configuration_source="built_in_mock",
                stream=False,
                max_retries=0,
                usage=None,
                latency_ms=(time.perf_counter() - started) * 1000.0,
            )
        except Exception as exc:  # schema and invariant failures fail as one unit
            return deterministic_fallback(
                baseline,
                envelope=envelope,
                reason=f"mock decision validation failed: {exc}",
                llm_status="validation_failed",
                adapter="mock",
                provider="mock",
                model="constrained-deterministic-mock-v1",
                configuration_source="built_in_mock",
                latency_ms=(time.perf_counter() - started) * 1000.0,
            )

    try:
        config = load_chat_model_config(runtime_config=runtime_config)
    except Exception as exc:
        return deterministic_fallback(
            baseline,
            envelope=envelope,
            reason=f"invalid LLM configuration: {exc}",
            llm_status="configuration_error",
        )
    if config is None:
        return deterministic_fallback(
            baseline,
            envelope=envelope,
            reason="missing generic LLM API configuration",
            llm_status="not_configured",
        )

    started = time.perf_counter()
    messages = build_llm_agent_brain_messages(decision_envelope=envelope)
    prompt_sha256 = canonical_messages_sha256(messages)
    request_attempted = False
    failure_metadata: dict[str, Any] = {}
    try:
        client = create_chat_model_client(config)
        record_llm_call(
            caller="agent_brain",
            mode="llm_api",
            adapter=config.adapter,
            provider_id=config.provider_id,
            model=config.model,
        )
        request_attempted = True
        response = client.chat(messages, caller="agent_brain")
        decision = parse_and_validate_agent_decision(
            response.content,
            envelope=envelope,
        )
        result = _successful_result(
            deterministic_brain=baseline,
            envelope=envelope,
            decision=decision,
            status="ok",
            adapter=response.adapter,
            provider=response.provider_id,
            model=response.model,
            configuration_source=config.configuration_source,
            stream=response.stream,
            max_retries=config.max_retries,
            usage=response.usage,
            latency_ms=(time.perf_counter() - started) * 1000.0,
            provider_metadata=response.raw_metadata,
        )
        result["llm_prompt_sha256"] = prompt_sha256
        return result
    except AgentDecisionValidationError as exc:
        status = "validation_failed"
        reason = str(exc)
    except ChatModelError as exc:
        status = exc.status
        reason = str(exc)
        failure_metadata = {
            "http_status": exc.status_code,
            "request_id": exc.request_id,
        }
    except Exception as exc:  # provider/parsing failures are fail-closed to baseline
        status = "failed"
        reason = str(exc)
    reason = redact_sensitive_text(
        reason,
        secrets=(config.api_key_value(),),
    )
    result = deterministic_fallback(
        baseline,
        envelope=envelope,
        reason=reason,
        llm_status=status,
        adapter=config.adapter,
        provider=config.provider_id,
        model=config.model,
        configuration_source=config.configuration_source,
        stream=config.stream,
        max_retries=config.max_retries,
        latency_ms=(time.perf_counter() - started) * 1000.0,
        provider_metadata=failure_metadata,
    )
    if request_attempted:
        result["llm_prompt_sha256"] = prompt_sha256
    return result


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


__all__ = [
    "LLMAgentBrain",
    "build_llm_agent_brain_messages",
    "build_mock_llm_decision",
    "canonical_messages_sha256",
    "run_llm_agent_brain",
]
