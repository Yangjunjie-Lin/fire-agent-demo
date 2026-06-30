from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    from fire_agent_demo.agent.behavior import run_behavior_demo
except ImportError:
    from fire_agent_demo.behavior import run_behavior_demo

from fire_agent_demo.agent.brain import run_agent_brain
from fire_agent_demo.agent.brain_router import run_agent_brain_with_mode
from fire_agent_demo.agent.response_composer import compose_response
from fire_agent_demo.agent.safety_checker import run_safety_checker
from fire_agent_demo.agent.human_in_the_loop import run_human_in_the_loop
from fire_agent_demo.agent.final_response_composer import compose_final_response
from fire_agent_demo.llm.output_safety import guard_llm_briefing_result
from fire_agent_demo.security.audit_log import AuditLogger
from fire_agent_demo.security.crypto_auth import (
    create_encrypted_signed_message,
    decrypt_and_verify_message,
    generate_key_pair_pem,
)


DEFAULT_SCENARIO = (
    "购物中心A三楼电气间起火，现场浓烟较大，疑似有人被困，"
    "东侧疏散通道被杂物堵塞。"
)


def build_approve_all_responses(safety_result: dict[str, Any]) -> dict[str, Any]:
    responses: dict[str, Any] = {}

    for item in safety_result.get("required_confirmations", []):
        if not isinstance(item, dict):
            continue

        confirmation_id = item.get("confirmation_id")
        if confirmation_id:
            responses[str(confirmation_id)] = {
                "status": "approved",
                "operator": "demo_operator",
                "note": "Approved in secure pipeline demo mode.",
            }

    return responses


def build_operator_request_payload(
    scenario: str,
    *,
    client_app: str = "secure_demo_console",
) -> dict[str, Any]:
    return {
        "request_type": "fire_emergency_scenario",
        "scenario": scenario,
        "client_app": client_app,
        "real_world_execution_requested": False,
    }


def build_unavailable_llm_briefing(
    reason: str,
    *,
    output_language: str = "zh-CN",
) -> dict[str, Any]:
    return {
        "status": "skipped",
        "reason": reason,
        "content": None,
        "output_language": output_language,
        "safety_note": (
            "LLM briefing is optional. The deterministic final response remains "
            "the source of truth for safety-gated demo output."
        ),
    }


def maybe_generate_llm_briefing(
    pipeline_payload: dict[str, Any],
    *,
    enabled: bool,
    output_language: str = "zh-CN",
) -> dict[str, Any]:
    """Generate an optional LLM-assisted briefing without breaking the pipeline.

    The LLM layer is auxiliary only. It must not override Safety Checker,
    Human-in-the-loop, final_response_allowed, or real_world_execution_allowed.
    """
    if not enabled:
        return build_unavailable_llm_briefing(
            "LLM briefing disabled.",
            output_language=output_language,
        )

    final_response = pipeline_payload.get("final_response_composer", {})
    if isinstance(final_response, dict) and final_response.get(
        "real_world_execution_allowed"
    ) is True:
        return {
            "status": "blocked",
            "reason": "Unexpected real_world_execution_allowed=True.",
            "content": None,
            "output_language": output_language,
            "safety_note": (
                "LLM briefing was blocked because this demo must never authorize "
                "real-world emergency execution."
            ),
        }

    try:
        from fire_agent_demo.llm.briefing_generator import generate_llm_briefing
    except ImportError as exc:
        return build_unavailable_llm_briefing(
            f"LLM module is not available yet: {exc}",
            output_language=output_language,
        )

    try:
        llm_briefing = generate_llm_briefing(
            pipeline_payload,
            enabled=True,
            output_language=output_language,
        )

        return guard_llm_briefing_result(llm_briefing)
    except Exception as exc:
        return {
            "status": "failed",
            "reason": str(exc),
            "content": None,
            "output_language": output_language,
            "fallback": "Use deterministic final_response_composer.display_text.",
            "safety_note": (
                "LLM briefing failed. The deterministic final response remains "
                "available and safety-gated."
            ),
        }


def run_agent_pipeline_from_verified_request(
    scenario: str,
    *,
    human_responses: dict[str, Any] | None = None,
    audit_logger: AuditLogger | None = None,
    enable_llm_briefing: bool = False,
    llm_briefing_output_language: str = "zh-CN",
    agent_brain_mode: str = "rule_based",
    enable_llm_agent_brain: bool = True,
    dynamic_state_backend: str = "mock",
    dynamic_state_db_path: str | Path | None = None,
) -> dict[str, Any]:
    behavior_payload = run_behavior_demo(
        scenario,
        tool_dynamic_state_backend=dynamic_state_backend,
        tool_dynamic_state_db_path=dynamic_state_db_path,
    )

    if audit_logger:
        audit_logger.append(
            stage="behavior_pipeline",
            actor="fire_agent_system",
            action="run_input_to_4c_pipeline",
            input_payload={"scenario": scenario},
            output_payload={
                "stage": behavior_payload.get("stage"),
                "risk_level": behavior_payload.get("structured_incident", {}).get(
                    "risk_level"
                ),
                "routes": behavior_payload.get("routing_decision", {}).get("routes"),
                "tool_mode": behavior_payload.get("tool_results", {}).get("tool_mode"),
                "dynamic_state_backend": behavior_payload.get("tool_results", {}).get(
                    "dynamic_state_backend"
                ),
                "state_source": behavior_payload.get("tool_results", {}).get(
                    "state_source"
                ),
            },
        )

    agent_brain_result = run_agent_brain_with_mode(
        behavior_payload,
        mode=agent_brain_mode,
        enable_llm=enable_llm_agent_brain,
    )

    if audit_logger:
        audit_logger.append(
            stage="agent_brain",
            actor="fire_agent_system",
            action="generate_candidate_and_blocked_actions",
            input_payload={
                "behavior_stage": behavior_payload.get("stage"),
                "risk_level": behavior_payload.get("structured_incident", {}).get(
                    "risk_level"
                ),
            },
            output_payload={
                "stage": agent_brain_result.get("stage"),
                "mode": agent_brain_result.get("mode"),
                "llm_status": agent_brain_result.get("llm_status"),
                "fallback_used": agent_brain_result.get("fallback_used"),
                "llm_error_reason": agent_brain_result.get("llm_error_reason"),
                "critical_finding_count": len(
                    agent_brain_result.get("critical_findings", [])
                ),
                "candidate_action_count": len(
                    agent_brain_result.get("candidate_actions", [])
                ),
                "blocked_action_count": len(
                    agent_brain_result.get("blocked_actions", [])
                ),
                "missing_confirmation_count": len(
                    agent_brain_result.get("missing_confirmations", [])
                ),
            },
        )

    response = compose_response(agent_brain_result, input_text=scenario)

    if audit_logger:
        audit_logger.append(
            stage="response_composer",
            actor="fire_agent_system",
            action="compose_intermediate_briefing",
            input_payload={"agent_brain_stage": agent_brain_result.get("stage")},
            output_payload={
                "stage": response.get("stage"),
                "mode": response.get("mode"),
            },
        )

    safety_result = run_safety_checker(agent_brain_result)

    if audit_logger:
        audit_logger.append(
            stage="safety_checker",
            actor="fire_agent_system",
            action="validate_candidate_actions",
            input_payload={
                "candidate_action_count": len(
                    agent_brain_result.get("candidate_actions", [])
                ),
                "blocked_action_count": len(
                    agent_brain_result.get("blocked_actions", [])
                ),
            },
            output_payload={
                "status": safety_result.get("status"),
                "requires_human_confirmation": safety_result.get(
                    "requires_human_confirmation"
                ),
                "approved_candidate_action_count": len(
                    safety_result.get("approved_candidate_actions", [])
                ),
                "required_confirmation_count": len(
                    safety_result.get("required_confirmations", [])
                ),
            },
        )

    hitl_result = run_human_in_the_loop(
        safety_result,
        human_responses=human_responses,
    )

    if audit_logger:
        audit_logger.append(
            stage="human_in_the_loop",
            actor="demo_operator",
            action="review_required_confirmations",
            input_payload={
                "safety_status": safety_result.get("status"),
                "provided_response_count": len(human_responses or {}),
            },
            output_payload={
                "status": hitl_result.get("status"),
                "summary": hitl_result.get("summary"),
                "operator_decision": hitl_result.get("operator_decision"),
            },
        )

    full_payload = {
        "input": scenario,
        "behavior": behavior_payload,
        "agent_brain": agent_brain_result,
        "response_composer": response,
        "safety_checker": safety_result,
        "human_in_the_loop": hitl_result,
    }

    final_response = compose_final_response(full_payload, input_text=scenario)
    full_payload["final_response_composer"] = final_response

    if audit_logger:
        audit_logger.append(
            stage="final_response_composer",
            actor="fire_agent_system",
            action="compose_final_assistive_response",
            input_payload={
                "hitl_status": hitl_result.get("status"),
                "final_response_allowed": hitl_result.get(
                    "operator_decision", {}
                ).get("final_response_allowed"),
            },
            output_payload={
                "final_status": final_response.get("final_status"),
                "final_response_allowed": final_response.get(
                    "final_response_allowed"
                ),
                "real_world_execution_allowed": final_response.get(
                    "real_world_execution_allowed"
                ),
            },
        )

    llm_briefing = maybe_generate_llm_briefing(
        full_payload,
        enabled=enable_llm_briefing,
        output_language=llm_briefing_output_language,
    )
    full_payload["llm_briefing"] = llm_briefing

    if audit_logger:
        audit_logger.append(
            stage="llm_briefing",
            actor="fire_agent_system",
            action="generate_optional_llm_assisted_briefing",
            input_payload={
                "enabled": enable_llm_briefing,
                "output_language": llm_briefing_output_language,
                "final_status": final_response.get("final_status"),
                "final_response_allowed": final_response.get(
                    "final_response_allowed"
                ),
                "real_world_execution_allowed": final_response.get(
                    "real_world_execution_allowed"
                ),
            },
            output_payload={
                "status": llm_briefing.get("status"),
                "provider": llm_briefing.get("provider"),
                "model": llm_briefing.get("model"),
                "output_language": llm_briefing.get("output_language"),
                "reason": llm_briefing.get("reason"),
                "output_safety_status": llm_briefing.get("output_safety", {}).get("status"),
                "output_safety_passed": llm_briefing.get("output_safety", {}).get("passed"),
            },
        )

    return full_payload


def run_secure_full_pipeline_demo(
    scenario: str = DEFAULT_SCENARIO,
    *,
    approve_all: bool = False,
    reject_confirmation_ids: list[str] | None = None,
    audit_path: str | Path | None = None,
    operator_keys: dict[str, str] | None = None,
    system_keys: dict[str, str] | None = None,
    enable_llm_briefing: bool = False,
    llm_briefing_output_language: str = "zh-CN",
    agent_brain_mode: str = "rule_based",
    enable_llm_agent_brain: bool = True,
    dynamic_state_backend: str = "mock",
    dynamic_state_db_path: str | Path | None = None,
) -> dict[str, Any]:
    operator_keys = operator_keys or generate_key_pair_pem()
    system_keys = system_keys or generate_key_pair_pem()

    audit_logger = AuditLogger(audit_path) if audit_path else None

    request_payload = build_operator_request_payload(scenario)

    encrypted_operator_request = create_encrypted_signed_message(
        payload=request_payload,
        signer_id="operator_demo",
        signer_private_key_pem=operator_keys["private_key_pem"],
        recipient_id="fire_agent_system",
        recipient_public_key_pem=system_keys["public_key_pem"],
    )

    request_verification = decrypt_and_verify_message(
        encrypted_envelope=encrypted_operator_request,
        recipient_private_key_pem=system_keys["private_key_pem"],
        sender_public_key_pem=operator_keys["public_key_pem"],
        expected_sender_id="operator_demo",
        expected_recipient_id="fire_agent_system",
    )

    if audit_logger:
        audit_logger.append(
            stage="crypto_auth_request",
            actor="fire_agent_system",
            action="decrypt_and_verify_operator_request",
            input_payload={
                "encrypted_message_id": encrypted_operator_request.get("message_id"),
                "sender_id": encrypted_operator_request.get("sender_id"),
                "recipient_id": encrypted_operator_request.get("recipient_id"),
                "encryption_alg": encrypted_operator_request.get("encryption_alg"),
            },
            output_payload={
                "valid": request_verification.get("valid"),
                "decrypted": request_verification.get("decrypted"),
                "signature_valid": request_verification.get("signature_valid"),
                "reason": request_verification.get("reason"),
            },
        )

    if not request_verification.get("valid"):
        response_payload = {
            "response_type": "secure_pipeline_rejected",
            "accepted": False,
            "reason": request_verification.get("reason"),
            "real_world_execution_allowed": False,
        }

        encrypted_system_response = create_encrypted_signed_message(
            payload=response_payload,
            signer_id="fire_agent_system",
            signer_private_key_pem=system_keys["private_key_pem"],
            recipient_id="operator_demo",
            recipient_public_key_pem=operator_keys["public_key_pem"],
        )

        operator_response_verification = decrypt_and_verify_message(
            encrypted_envelope=encrypted_system_response,
            recipient_private_key_pem=operator_keys["private_key_pem"],
            sender_public_key_pem=system_keys["public_key_pem"],
            expected_sender_id="fire_agent_system",
            expected_recipient_id="operator_demo",
        )

        return {
            "stage": "secure_full_pipeline_demo_v1",
            "status": "request_rejected",
            "operator_request": encrypted_operator_request,
            "request_verification": request_verification,
            "encrypted_system_response": encrypted_system_response,
            "operator_response_verification": operator_response_verification,
            "audit": audit_logger.verify() if audit_logger else None,
        }

    verified_payload = request_verification["payload"]
    verified_scenario = verified_payload["scenario"]

    human_responses: dict[str, Any] = {}

    if approve_all:
        preview_behavior = run_behavior_demo(
            verified_scenario,
            tool_dynamic_state_backend=dynamic_state_backend,
            tool_dynamic_state_db_path=dynamic_state_db_path,
        )
        preview_brain = run_agent_brain(preview_behavior)
        preview_safety = run_safety_checker(preview_brain)
        human_responses.update(build_approve_all_responses(preview_safety))

    for confirmation_id in reject_confirmation_ids or []:
        human_responses[confirmation_id] = {
            "status": "rejected",
            "operator": "demo_operator",
            "note": "Rejected in secure pipeline demo mode.",
        }

    pipeline_result = run_agent_pipeline_from_verified_request(
        verified_scenario,
        human_responses=human_responses,
        audit_logger=audit_logger,
        enable_llm_briefing=enable_llm_briefing,
        llm_briefing_output_language=llm_briefing_output_language,
        agent_brain_mode=agent_brain_mode,
        enable_llm_agent_brain=enable_llm_agent_brain,
        dynamic_state_backend=dynamic_state_backend,
        dynamic_state_db_path=dynamic_state_db_path,
    )

    final_response = pipeline_result["final_response_composer"]
    agent_brain = pipeline_result.get("agent_brain", {})
    tool_results = pipeline_result.get("behavior", {}).get("tool_results", {})

    response_payload = {
        "response_type": "secure_pipeline_final_response",
        "request_message_id": encrypted_operator_request.get("message_id"),
        "request_payload_hash": request_verification.get("payload_hash"),
        "dynamic_state_backend": tool_results.get("dynamic_state_backend"),
        "dynamic_state_source": tool_results.get("state_source"),
        "agent_brain_mode": agent_brain.get("mode"),
        "agent_brain_llm_status": agent_brain.get("llm_status"),
        "agent_brain_fallback_used": agent_brain.get("fallback_used"),
        "final_status": final_response.get("final_status"),
        "final_response_allowed": final_response.get("final_response_allowed"),
        "real_world_execution_allowed": final_response.get(
            "real_world_execution_allowed"
        ),
        "display_text": final_response.get("display_text"),
        "llm_briefing_status": pipeline_result.get("llm_briefing", {}).get("status"),
        "llm_briefing_output_language": pipeline_result.get("llm_briefing", {}).get(
            "output_language"
        ),
    }

    encrypted_system_response = create_encrypted_signed_message(
        payload=response_payload,
        signer_id="fire_agent_system",
        signer_private_key_pem=system_keys["private_key_pem"],
        recipient_id="operator_demo",
        recipient_public_key_pem=operator_keys["public_key_pem"],
    )

    operator_response_verification = decrypt_and_verify_message(
        encrypted_envelope=encrypted_system_response,
        recipient_private_key_pem=operator_keys["private_key_pem"],
        sender_public_key_pem=system_keys["public_key_pem"],
        expected_sender_id="fire_agent_system",
        expected_recipient_id="operator_demo",
    )

    if audit_logger:
        audit_logger.append(
            stage="crypto_auth_response",
            actor="operator_demo",
            action="decrypt_and_verify_system_response",
            input_payload={
                "encrypted_message_id": encrypted_system_response.get("message_id"),
                "sender_id": encrypted_system_response.get("sender_id"),
                "recipient_id": encrypted_system_response.get("recipient_id"),
                "encryption_alg": encrypted_system_response.get("encryption_alg"),
            },
            output_payload={
                "valid": operator_response_verification.get("valid"),
                "decrypted": operator_response_verification.get("decrypted"),
                "signature_valid": operator_response_verification.get(
                    "signature_valid"
                ),
                "reason": operator_response_verification.get("reason"),
            },
        )

    audit_result = audit_logger.verify() if audit_logger else None

    return {
        "stage": "secure_full_pipeline_demo_v1",
        "mode": "crypto_auth_v1_1_plus_audit_v1_plus_agent_pipeline",
        "status": "completed",
        "operator_request": encrypted_operator_request,
        "request_verification": request_verification,
        "agent_pipeline": pipeline_result,
        "encrypted_system_response": encrypted_system_response,
        "operator_response_verification": operator_response_verification,
        "audit": audit_result,
        "audit_path": str(audit_logger.path) if audit_logger else None,
    }


class SecureOrchestrator:
    def run(
        self,
        scenario: str = DEFAULT_SCENARIO,
        *,
        approve_all: bool = False,
        reject_confirmation_ids: list[str] | None = None,
        audit_path: str | Path | None = None,
        enable_llm_briefing: bool = False,
        llm_briefing_output_language: str = "zh-CN",
        agent_brain_mode: str = "rule_based",
        enable_llm_agent_brain: bool = True,
        dynamic_state_backend: str = "mock",
        dynamic_state_db_path: str | Path | None = None,
    ) -> dict[str, Any]:
        return run_secure_full_pipeline_demo(
            scenario=scenario,
            approve_all=approve_all,
            reject_confirmation_ids=reject_confirmation_ids,
            audit_path=audit_path,
            enable_llm_briefing=enable_llm_briefing,
            llm_briefing_output_language=llm_briefing_output_language,
            agent_brain_mode=agent_brain_mode,
            enable_llm_agent_brain=enable_llm_agent_brain,
            dynamic_state_backend=dynamic_state_backend,
            dynamic_state_db_path=dynamic_state_db_path,
        )
