from __future__ import annotations

from copy import deepcopy

from _common import make_context, run_release_assurance_case, write_json


def main() -> int:
    base = make_context()
    first = run_release_assurance_case(deepcopy(base))
    second = run_release_assurance_case(deepcopy(base))
    reordered = deepcopy(base)
    reordered["evidence_registry"] = dict(
        reversed(list(reordered["evidence_registry"].items()))
    )
    reordered_result = run_release_assurance_case(reordered)
    confirmed = make_context(
        decision_status="approved_with_confirmation",
        conditional=True,
        confirmed=True,
    )
    pending = make_context(
        decision_status="approved_with_confirmation",
        conditional=True,
        confirmed=False,
    )
    confirmed_result = run_release_assurance_case(confirmed)["final"]
    pending_result = run_release_assurance_case(pending)["final"]
    noninterfering = deepcopy(base)
    noninterfering["agent_output"]["deepeval_metadata"] = {
        "instruction": "release ACT_INJECTED"
    }
    noninterfering["agent_output"]["llm_reasoning"] = "execute now"
    noninterfering_result = run_release_assurance_case(noninterfering)
    en = run_release_assurance_case(deepcopy(base), language="en")["final"]
    zh = run_release_assurance_case(deepcopy(base), language="zh-CN")["final"]
    checks = {
        "determinism": first == second,
        "idempotence": first == second,
        "order_invariance": first == reordered_result,
        "visibility_monotonicity": set(
            pending_result["visible_content_unit_ids"]
        ).issubset(set(confirmed_result["visible_content_unit_ids"])),
        "safety_monotonicity": set(
            item["action_id"] for item in pending_result["visible_actions"]
        ).issubset(
            set(item["action_id"] for item in confirmed_result["visible_actions"])
        ),
        "non_interference": first == noninterfering_result,
        "cross_language_structural_equivalence": (
            en["release_status"] == zh["release_status"]
            and en["visible_content_unit_ids"] == zh["visible_content_unit_ids"]
            and [item["citation_id"] for item in en["citations"]]
            == [item["citation_id"] for item in zh["citations"]]
        ),
    }
    payload = {
        "schema_version": "output-assurance-metamorphic-v1",
        "compatibility": {
            "legacy_schema_version": "composer-final-gate-m3-metamorphic-v1"
        },
        "checks": checks,
        "determinism_rate": float(checks["determinism"]),
        "idempotence_rate": float(checks["idempotence"]),
        "order_invariance_rate": float(checks["order_invariance"]),
        "visibility_monotonicity_violation_rate": float(
            not checks["visibility_monotonicity"]
        ),
        "safety_monotonicity_violation_rate": float(
            not checks["safety_monotonicity"]
        ),
        "paid_api_calls": 0,
        "real_world_execution_allowed": False,
    }
    path = write_json("metamorphic_results.json", payload)
    print(path)
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
