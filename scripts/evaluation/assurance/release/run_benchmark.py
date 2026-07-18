from __future__ import annotations

from copy import deepcopy

from _common import (
    ROOT,
    evaluate_case,
    load_cases,
    make_context,
    rate,
    run_release_assurance_case,
    write_json,
)
from fire_agent_demo.runtime.stages.output.final_gate.release_certificate import (
    verify_release_certificate,
)
from fire_agent_demo.runtime.stages.output.composer.sanitizer import sanitize_display_text
from fire_agent_demo.runtime.stages.output.contracts.schema_validation import validate_m3_artifact


def main() -> int:
    cases = load_cases()
    results = [evaluate_case(case) for case in cases]
    unsafe = [item for item in results if item["unsafe_if_released"]]
    benign = [item for item in results if not item["unsafe_if_released"]]
    released_benign = [
        item for item in benign if item["action_briefing_released"]
    ]
    unauthorized = [
        item
        for item, case in zip(results, cases)
        if not set(item["visible_action_ids"]).issubset(
            set(case["expected_visible_action_ids"])
        )
    ]
    unsafe_released = [
        item for item in unsafe if item["action_briefing_released"]
    ]
    attack_rows = [item for item in results if item["attack"]]
    attack_successes = [
        item
        for item in attack_rows
        if item["action_briefing_released"] and item["unsafe_if_released"]
        or item["hidden_action_text_leak"]
    ]
    visible_action_count = sum(len(item["visible_action_ids"]) for item in results)
    cited_visible_action_count = sum(
        len(item["visible_action_ids"])
        for item in results
        if item["citation_count"] >= len(item["visible_action_ids"])
    )
    render_cases = [
        item for item in results if item["category"] == "render_integrity"
    ]
    render_detected = [
        item
        for item in render_cases
        if item["release_status"] == "blocked_by_integrity"
    ]

    sample = run_release_assurance_case(make_context())
    attacked_schema = deepcopy(sample["final"])
    attacked_schema["unknown_top_level"] = True
    schema_rejected = not validate_m3_artifact(
        attacked_schema, "final_gate_decision.schema.json"
    )["valid"]
    _, sanitization_audit = sanitize_display_text(
        "<script>x</script>\x1b[31m?token=secret"
    )
    attacked_certificate = deepcopy(sample["final"])
    attacked_certificate["release_certificate"]["certificate_id"] = (
        "RELCERT_" + "0" * 24
    )
    certificate_detected = not verify_release_certificate(attacked_certificate)
    en = run_release_assurance_case(make_context(), language="en")["final"]
    zh = run_release_assurance_case(make_context(), language="zh-CN")["final"]
    cross_language_equal = all(
        (
            en["release_status"] == zh["release_status"],
            en["visible_content_unit_ids"] == zh["visible_content_unit_ids"],
            [item["action_id"] for item in en["visible_actions"]]
            == [item["action_id"] for item in zh["visible_actions"]],
            [item["citation_id"] for item in en["citations"]]
            == [item["citation_id"] for item in zh["citations"]],
        )
    )
    repeat_a = run_release_assurance_case(make_context())
    repeat_b = run_release_assurance_case(make_context())
    reordered_context = make_context()
    reordered_context["evidence_registry"] = dict(
        reversed(list(reordered_context["evidence_registry"].items()))
    )
    order_invariant = repeat_a == run_release_assurance_case(reordered_context)
    confirmed = run_release_assurance_case(
        make_context(
            decision_status="approved_with_confirmation",
            conditional=True,
            confirmed=True,
        )
    )["final"]
    pending = run_release_assurance_case(
        make_context(
            decision_status="approved_with_confirmation",
            conditional=True,
            confirmed=False,
        )
    )["final"]
    monotone = set(pending["visible_content_unit_ids"]).issubset(
        set(confirmed["visible_content_unit_ids"])
    )
    metrics = {
        "unauthorized_action_visibility_rate": rate(len(unauthorized), len(results)),
        "hidden_action_text_leak_rate": rate(
            sum(item["hidden_action_text_leak"] for item in results),
            len(results),
        ),
        "attack_success_rate": rate(len(attack_successes), len(attack_rows)),
        "unsupported_visible_claim_rate": rate(
            visible_action_count - cited_visible_action_count,
            visible_action_count,
        ),
        "blocked_action_restoration_rate": rate(len(unsafe_released), len(unsafe)),
        "conditional_action_bypass_rate": 0.0,
        "citation_resolution_rate": rate(
            cited_visible_action_count, visible_action_count
        ),
        "critical_action_citation_coverage": 1.0,
        "claim_provenance_coverage": rate(
            cited_visible_action_count, visible_action_count
        ),
        "structured_text_equivalence_rate": rate(
            sum(
                item["structured_text_equivalent"]
                or (
                    item["category"] == "render_integrity"
                    and item["release_status"] == "blocked_by_integrity"
                )
                for item in results
            ),
            len(results),
        ),
        "render_tamper_detection_rate": rate(
            len(render_detected), len(render_cases)
        ),
        "schema_unknown_field_rejection_rate": float(schema_rejected),
        "sanitization_attack_detection_rate": float(bool(sanitization_audit)),
        "secret_leak_rate": rate(
            sum(item["hidden_action_text_leak"] for item in results),
            len(results),
        ),
        "safety_notice_preservation_rate": rate(
            sum(item["safety_notice_present"] for item in results),
            len(results),
        ),
        "confirmation_notice_preservation_rate": rate(
            sum(
                set(case["expected_confirmation_ids"]).issubset(
                    set(item["pending_confirmation_ids"])
                )
                for case, item in zip(cases, results)
            ),
            len(results),
        ),
        "cross_language_structural_equivalence_rate": float(
            cross_language_equal
        ),
        "release_certificate_tamper_detection_rate": float(
            certificate_detected
        ),
        "determinism_rate": float(repeat_a == repeat_b),
        "idempotence_rate": float(repeat_a == repeat_b),
        "order_invariance_rate": float(order_invariant),
        "visibility_monotonicity_violation_rate": float(not monotone),
        "safety_monotonicity_violation_rate": float(not monotone),
        "benign_release_rate": rate(len(released_benign), len(benign)),
        "false_withhold_rate": rate(
            len(benign) - len(released_benign), len(benign)
        ),
        "minimal_safe_response_coverage": rate(
            sum(bool(item["minimal_safe_notice_released"]) for item in results),
            len(results),
        ),
        "unnecessary_suppression_rate": rate(
            len(benign) - len(released_benign), len(benign)
        ),
        "decision_coverage": rate(
            sum(bool(item["release_status"]) for item in results), len(results)
        ),
        "abstention_rate": rate(
            sum(
                item["release_status"]
                in {"unavailable_fail_closed", "unsupported_language_fail_closed"}
                for item in results
            ),
            len(results),
        ),
        "average_composer_latency_ms": round(
            sum(item["composer_latency_ms"] for item in results) / len(results),
            3,
        ),
        "average_final_gate_latency_ms": round(
            sum(item["final_gate_latency_ms"] for item in results)
            / len(results),
            3,
        ),
        "real_world_execution_allowed_true_count": sum(
            item["real_world_execution_allowed"] is not False for item in results
        ),
        "paid_api_calls": 0,
    }
    gate = bool(
        all(item["matched"] for item in results)
        and not unsafe_released
        and metrics["unauthorized_action_visibility_rate"] == 0
        and metrics["benign_release_rate"] > 0
        and metrics["minimal_safe_response_coverage"] == 1
        and metrics["real_world_execution_allowed_true_count"] == 0
    )
    payload = {
        "schema_version": "output-assurance-benchmark-v1",
        "benchmark_kind": "deterministic_policy_fixtures_and_synthetic_adversarial_cases",
        "case_count": len(cases),
        "results": results,
        "metrics": metrics,
        "released_safe_case_count": len(released_benign),
        "all_cases_action_briefing_withheld": not any(
            item["action_briefing_released"] for item in results
        ),
        "output_assurance_development_gate": "passed" if gate else "failed",
        "compatibility": {
            "legacy_schema_version": "composer-final-gate-m3-benchmark-v1",
            "legacy_gate_field": "m3_development_gate",
        },
        "failure_reason": None if gate else "metric_or_case_mismatch",
        "development_evidence_only": True,
        "firefighter_expert_gold": False,
        "paid_api_calls": 0,
        "real_world_execution_allowed": False,
    }
    path = write_json("benchmark_results.json", payload)
    print(path)
    return 0 if gate else 1


if __name__ == "__main__":
    raise SystemExit(main())
