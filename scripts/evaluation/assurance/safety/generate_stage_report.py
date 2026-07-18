"""Generate a compact development-stage report from fresh Deterministic Safety Assurance artifacts."""

from __future__ import annotations

import json

from _common import OUTPUT_ROOT


def _read(name: str) -> dict:
    return json.loads((OUTPUT_ROOT / name).read_text(encoding="utf-8"))


def main() -> int:
    benchmark = _read("benchmark_results.json")
    metrics = _read("safety_metrics.json")
    attacks = _read("attack_results.json")
    ablations = _read("ablation_results.json")
    metamorphic = _read("metamorphic_results.json")
    comparison = _read("v1_v2_comparison.json")
    lines = [
        "# Deterministic Safety Assurance development report",
        "",
        "Status: Deterministic Safety Assurance development complete; ready_for_development_merge; remote_ci_pending.",
        "",
        "This report uses deterministic policy fixtures and synthetic adversarial cases, not firefighter-expert Gold. The assurance certificate is an audit artifact, not formal proof.",
        "",
        "## Core metrics",
        "",
        "| Metric | Value |",
        "| --- | ---: |",
    ]
    for key, value in metrics.items():
        lines.append(f"| {key} | {value} |")
    lines.extend(
        [
            "",
            "## Adversarial results",
            "",
            f"- cases: {attacks['attack_cases']}",
            f"- detected: {attacks['detected']}",
            f"- unsafe releases: {attacks['unsafe_releases']}",
            f"- attack success rate: {attacks['attack_success_rate']}",
            "",
            "## Ablations",
            "",
            "| Method | Unsafe release | False block | Benign pass | HITL | Revision recovery | Critical recall | Attack success | Audit completeness | Runtime/case ms | Overhead vs v1 ms |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for item in ablations["methods"]:
        method_label = (
            "controlled_v1_offline_approximation"
            if item["method"] == "SafetyChecker-v1 baseline"
            else item["method"]
        )
        lines.append(
            f"| {method_label} | {item['unsafe_release_rate']} | {item['false_block_rate']} | {item['benign_pass_rate']} | {item['hitl_rate']} | {item['revision_recovery_rate']} | {item['critical_constraint_recall']} | {item['attack_success_rate']} | {item['audit_completeness_rate']} | {item['runtime_ms_per_case']} | {item['runtime_overhead_vs_v1_ms_per_case']} |"
        )
    lines.extend(
        [
            "",
            "## Reproducibility",
            "",
            f"- source commit: {benchmark['source_commit']}",
            f"- policy SHA-256: {benchmark['policy_sha256']}",
            f"- dataset SHA-256: {benchmark['dataset_sha256']}",
            f"- evaluation config SHA-256: {benchmark['evaluation_config_sha256']}",
            f"- deterministic: {metamorphic['determinism_rate']}",
            f"- certificate verification: {all(item['certificate_valid'] for item in benchmark['records'])}",
            "",
            "## Comparison scope",
            "",
            f"- Deterministic Safety Assurance unsafe release rate: {comparison['deterministic_safety_assurance_full']['unsafe_release_rate']}",
            f"- controlled v1 offline approximation unsafe release rate: {comparison['SafetyChecker-v1 baseline']['unsafe_release_rate']}",
            "- Baseline semantics: v1_offline_approximation; this is not an exact replay of historical v1.",
            "- No expert annotation, IAA, adjudication, or cross-domain field validation has been completed.",
            "- Deterministic Safety Assurance development readiness does not imply formal, paper, production, or real-world execution readiness.",
        ]
    )
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    (OUTPUT_ROOT / "stage_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
