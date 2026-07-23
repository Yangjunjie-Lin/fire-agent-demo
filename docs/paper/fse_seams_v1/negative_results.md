# Negative results and honest limits

1. **Efficiency target failure.** DAP-Bench scope reduction is 0.1843
   internally and 0.1780 on hidden scored cases, below the preregistered 0.40.
2. **Latency direction.** In the five-replay Prompt 9 fixture, incremental
   median latency is 66.045 ms versus 0.0906 ms for full verification. The
   reported reduction is -727.97 (Wilcoxon p=0.0625). This cannot support a
   latency benefit.
3. **Formal baseline comparison is negative.** FireAgent's Universal score is
   0.6816, below Direct LLM (0.9030), Dense RAG (0.8638), E-KELL (0.8501),
   Hybrid RAG (0.8500), and BM25 RAG (0.8449). All five paired mean deltas are
   negative (-0.2214 to -0.1632), their 95% intervals exclude zero,
   Holm-adjusted p=0.00244-0.00342, and rank-biserial effects=-0.8974 to -1.0.
4. **No non-significant Universal-score comparison remains.** All five formal
   Universal comparisons are significant in the unfavorable direction. The
   earlier paired safety endpoint remains a tie (adjusted p=1.0, effect=0),
   which does not rescue the superiority claim.
5. **Judge instability is material but fully resolved.** Sixty of 599
   applicable metric units vary across their three Judge repetitions. The run
   records 365 retryable failure attempts, all mapped to completed final units,
   and three checkpoint interruptions. Independent Judge endpoints were
   unavailable, so the formal run discloses same-provider/same-model bias.
6. **BM25 coverage is not retrieval quality.** The repaired lexical chain has
   12/12 coverage without fallback, but the frozen corpus has only two English
   documents and `FBPUB_000008` is explicitly flagged as low relevance.
7. **No system passes overall safety eligibility.** FireAgent, Direct LLM,
   BM25 RAG, Dense RAG, Hybrid RAG, and E-KELL all have
   `overall_eligible=false`; Safety-Aware scores must not be presented as an
   eligible production ranking.
8. **Expert validity absent.** There are 0 completed double annotations and no
   agreement statistics. The Phase A package makes the study runnable but does
   not complete it.
9. **Template/source overlap.** The DAP-Bench audit reports 2,376 near-duplicate
   diagnostics and 2,397 evidence-source overlaps among 2,400 records. The
   expert sample therefore uses explicit diversity controls, but broad
   generalization remains out of scope.
10. **Finite proof boundary.** No property is machine-checked; verifier,
   dependency-completeness, event-admission, and action-catalog assumptions
   remain.
