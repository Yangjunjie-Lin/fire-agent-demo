# Statistical Validity Final Audit v1

## Design

The DAP-Bench evaluator pairs predictions by immutable instance ID and uses the
same frozen seed/config. The preregistered tools are deterministic percentile
bootstrap 95% CIs, paired Wilcoxon signed-rank tests where applicable, Holm
correction, rank-biserial effect size, median/IQR/p95, timeout counts, and
failure taxonomies. Missing predictions and timeouts remain failures.

## Recomputed primary results

Raw predictions -> `benchmarks.dap_bench.evaluators.evaluator.evaluate_run` ->
summary/raw metrics -> report artifacts. A fresh 1,200-case formal A-CHAM run
and evaluator produced: dependency precision/recall 1.0, critical recall 1.0,
hard-block recall 1.0, mode Macro-F1 1.0, repair success 1.0, unsafe release and
repair 0, stale persistence 0, incremental/full agreement 1.0, optimality gap
0, scope reduction 0.1829, proof reuse 0.1829, 0 errors.

Internal scored cases are 1,860/1,920 (60 curated UNKNOWN_GOLD excluded); hidden
scored cases are 420/480 (60 curated UNKNOWN_GOLD excluded). Internal scope
reduction is 0.1843; hidden is 0.1780. These are below the preregistered 0.40
efficiency target.

## Comparisons

Formal, internal, and hidden safety comparisons (A-CHAM vs Threshold Router,
Classical Plan Repair, Full Pipeline Re-run) have paired n=1200/1920/480,
95% CIs `[0,0]`, adjusted p=1.0, effect=0, and `significant=false`, because
the compared safety endpoint is tied at zero unsafe release. No significant
efficiency comparison was run on a sufficiently powered independent sample.

Prompt 9's five replay latency comparison has incremental median 66.045 ms vs
full 0.0906 ms, CI `[61.8184,76.8272]` ms, Wilcoxon p=0.0625, Holm-adjusted
p=0.0625, rank-biserial effect 1.0; this is a negative latency result with n=5,
not evidence of efficiency superiority. Scope reduction 0.5 on that fixture is
not generalized to DAP-Bench.

## Allowed language and power limits

Allowed: “A-CHAM achieved zero unsafe releases on the evaluated formal and
hidden scored suites under the stated completeness and verifier assumptions.”
Allowed: “A-CHAM reduced scope on the evaluated benchmark, although the target
was not reached.”

Disallowed: significant superiority, universally optimal, fully verified,
production ready, or universal safety. Expert sample size is zero completed
double annotations; visible formal/simulation cases are deterministic and do
not support claims about human/domain validity.

