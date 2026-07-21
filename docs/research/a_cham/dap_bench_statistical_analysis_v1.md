# Statistical Analysis v1

Comparisons are paired by immutable instance ID and use the same seed/config. Deterministic core metrics are reported exactly; nontrivial comparisons also include deterministic percentile bootstrap 95% intervals, Wilcoxon signed-rank (or an explicitly justified paired alternative), Holm correction, rank-biserial effect size, median, IQR, p95, failure counts, and timeout accounting.

The implementation is in `benchmarks/dap_bench/statistics.py`. Missing predictions and timeouts remain failures and are never silently dropped. A claim of “significantly outperforms” requires adjusted p < 0.05, a pre-registered practical threshold, and a 95% CI excluding the no-effect region. Otherwise reports use comparable, higher in this sample, or inconclusive language.
