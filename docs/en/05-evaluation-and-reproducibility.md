# Evaluation and Reproducibility

All development gates are offline and deterministic. They use policy fixtures, synthetic adversarial cases, and mock model paths; they are development evidence only, not firefighter-expert Gold, paper-ready empirical validation, production validation, or formal verification.

## Canonical commands

```bash
python scripts/evaluation/assurance/run_benchmark.py --suite all
python scripts/evaluation/assurance/run_attacks.py --suite all
python scripts/evaluation/assurance/run_metamorphic.py --suite all
python scripts/evaluation/assurance/run_ablations.py --suite all
python scripts/evaluation/assurance/compare_baseline.py --suite all
python scripts/evaluation/assurance/generate_report.py --suite all

python scripts/evaluation/fireagent_bench/run_fireagent_bench.py --help
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --help
```

Use `--suite safety` or `--suite release` for the corresponding assurance surface. Historical v1 comparison is reported as `v1_offline_approximation` or `controlled_v1_approximation`; it is not represented as an exact replay of a historical online system.

Canonical Architecture Consolidation behavior equivalence compares the frozen `develop` baseline and current architecture using fixed inputs, configuration, resource bundle, seed, language, and offline model mode. Only timing, temporary paths, source SHA, workflow IDs, audit timestamps, and machine-specific absolute paths may be normalized. Runtime output, safety, release, and metric semantics must match.

```bash
python scripts/maintenance/compare_m4_behavior.py --baseline-sha <BASE_SHA>
python scripts/maintenance/check_architecture_convergence.py
python scripts/maintenance/check_documentation_links.py
```

Development gates leave `OPENAI_API_KEY`, judge credentials, and provider credentials empty. They enforce `real_world_execution_allowed=false`, `allow_persist=false`, and `paid_api_calls=0`.

Detailed FireAgent-Bench protocols remain under [evaluation/fireagent_bench](evaluation/fireagent_bench/README.md). Claims must distinguish deterministic fixture evidence, synthetic attacks, internal/curated splits, and genuine external holdouts.

The live integration protocol is documented in
[`../design/live-model-integration.md`](../design/live-model-integration.md).
It reports deterministic metrics separately from artifact-only DeepEval scores,
uses explicit N/A denominators, freezes prediction and capability manifests,
and records paired confidence intervals, multiple-comparison correction, and
development `insufficient_power` warnings. No provider alias is reported as an
official model identity, and no production or real-world readiness claim is made.
