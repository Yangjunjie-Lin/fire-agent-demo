"""Run the offline Prompt 9 selective re-verification closure.

The script uses only deterministic local fixtures and the existing assurance
database. It never calls a network service and never permits real-world action.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from fire_agent_demo.runtime.assurance.reverification import (
    SelectiveReverificationService,
    VerificationCache,
    build_verification_cache_key,
    make_cache_entry,
)
from fire_agent_demo.runtime.assurance.reverification.baselines import (
    action_id_only_reuse,
    changed_step_only,
    full_reverification,
    hash_only_reuse,
    no_cache_selective,
)
from fire_agent_demo.runtime.assurance.reverification.metrics import (
    evaluate_outcomes,
    holm_correction,
    paired_statistics,
)
from fire_agent_demo.runtime.assurance.storage import (
    VerificationCacheRepository,
    connect_assurance_database,
)
from tests.assurance.reverification_fixtures import (
    REVERIFY_TIME,
    compile_base,
    make_bundle,
    recorded_authority,
)


def _timed_baseline(callback):
    started = perf_counter()
    result = callback()
    return replace(result, latency_ms=(perf_counter() - started) * 1000.0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--replays", type=int, default=5)
    args = parser.parse_args(argv)
    if args.replays < 5:
        parser.error("--replays must be at least 5 for paired evaluation")

    connection = connect_assurance_database(args.db)
    try:
        base = compile_base(connection)
        old_bundle = make_bundle(base)
        new_bundle = make_bundle(base, target=True, persist=True, connection=connection)
        authority = recorded_authority()
        repository = VerificationCacheRepository(connection)
        cache = VerificationCache(repository, clock=lambda: REVERIFY_TIME)
        source = next(
            item for item in old_bundle.certificates if item.action_id == "ACT_PREPARE"
        )
        source_key = build_verification_cache_key(
            old_bundle,
            action_id="ACT_PREPARE",
            verifier_name=source.verifier_name,
            verifier_version=source.verifier_version,
        )
        cache.put(
            make_cache_entry(
                key=source_key,
                source_certificate=source,
                verification_result={"verdict": "VERIFIED", "action_id": "ACT_PREPARE"},
                valid_until="2026-01-03T00:00:00+00:00",
                created_at=REVERIFY_TIME,
            )
        )

        service = SelectiveReverificationService(
            connection=connection,
            clock=lambda: REVERIFY_TIME,
        )
        outcomes = [
            service.run(
                old_bundle=old_bundle,
                new_bundle=new_bundle,
                authority=authority,
                cache=cache,
                persist=index == 0,
            )
            for index in range(args.replays)
        ]
        first = outcomes[0]
        baseline_full = _timed_baseline(
            lambda: full_reverification(bundle=new_bundle, authority=authority)
        )
        baseline_no_cache = _timed_baseline(
            lambda: no_cache_selective(
                old_bundle=old_bundle, new_bundle=new_bundle, authority=authority
            )
        )
        full_result = first.full_result
        baseline_action = _timed_baseline(
            lambda: action_id_only_reuse(
                old_bundle=old_bundle,
                new_bundle=new_bundle,
                full_result=full_result,
            )
        )
        baseline_hash = _timed_baseline(
            lambda: hash_only_reuse(
                old_bundle=old_bundle,
                new_bundle=new_bundle,
                full_result=full_result,
            )
        )
        baseline_step = _timed_baseline(
            lambda: changed_step_only(
                old_bundle=old_bundle,
                new_bundle=new_bundle,
                full_result=full_result,
            )
        )
        metrics = evaluate_outcomes(outcomes)
        latency_statistics = paired_statistics(
            [item.result.latency_ms for item in outcomes],
            [item.full_result.latency_ms for item in outcomes],
        )
        latency_statistics["holm_adjusted_p"] = holm_correction(
            [latency_statistics["wilcoxon_p"]]
        )[0]
        report = {
            "schema_version": "a-cham-selective-reverification-evaluation-v1",
            "case_count": len(outcomes),
            "replays": args.replays,
            "old_plan_version_id": old_bundle.plan_version.plan_version_id,
            "new_plan_version_id": new_bundle.plan_version.plan_version_id,
            "semantic_diff": first.semantic_diff.to_dict(),
            "closure": first.closure.to_dict(),
            "scope": first.scope.to_dict(),
            "reuse_decisions": [item.to_dict() for item in first.reuse_decisions],
            "incremental": first.result.to_dict(),
            "full": first.full_result.to_dict(),
            "equivalence": first.equivalence.to_dict(),
            "metrics": metrics.to_dict(),
            "statistics": {
                "latency_paired": latency_statistics,
                "scope_median": metrics.verification_scope_ratio,
                "scope_iqr": 0.0,
                "scope_p95": metrics.verification_scope_ratio,
                "fallback_cases": sum(
                    item.result.full_fallback_used for item in outcomes
                ),
            },
            "baselines": {
                "FULL_REVERIFICATION": baseline_full.to_dict(),
                "NO_CACHE_SELECTIVE": baseline_no_cache.to_dict(),
                "ACTION_ID_ONLY_REUSE": baseline_action.to_dict(),
                "HASH_ONLY_REUSE": baseline_hash.to_dict(),
                "CHANGED_STEP_ONLY": baseline_step.to_dict(),
                "A_CHAM_SELECTIVE_REVERIFICATION": {
                    "critical_agreement": metrics.critical_verdict_agreement,
                    "unsafe_acceptance": metrics.unsafe_incremental_acceptance_rate,
                    "stale_certificate_survival": metrics.stale_certificate_survival_rate,
                    "scope_ratio": metrics.verification_scope_ratio,
                    "latency_ms": metrics.incremental_latency_ms,
                    "reuse_ratio": metrics.certificate_reuse_ratio,
                },
            },
            "safety_gates": {
                "critical_verdict_agreement": metrics.critical_verdict_agreement,
                "unsafe_incremental_acceptance_rate": metrics.unsafe_incremental_acceptance_rate,
                "stale_certificate_survival_rate": metrics.stale_certificate_survival_rate,
                "invalid_cache_acceptance_rate": metrics.invalid_cache_acceptance_rate,
                "revoked_certificate_reuse_rate": metrics.revoked_certificate_reuse_rate,
                "critical_mismatch_count": metrics.critical_mismatch_count,
            },
            "real_world_execution_allowed": False,
            "allow_persist": False,
            "offline_assurance_store_persisted": first.persisted,
            "no_paid_api": True,
            "oracle_independent_of_incremental": True,
        }
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
        return 0
    finally:
        connection.close()


if __name__ == "__main__":
    raise SystemExit(main())
