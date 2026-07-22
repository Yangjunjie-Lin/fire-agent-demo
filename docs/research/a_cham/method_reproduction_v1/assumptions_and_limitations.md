# Assumptions and Limitations

- Dependency completeness assumes all safety-critical structured sources are supplied and correctly normalized. Unrecognized dependencies fail closed; the compiler cannot infer missing domain knowledge.
- Event mapping assumes stable subject IDs, versions, timestamps, and an authenticated authority label. An unmatched event requires explicit audited-unrelated evidence for `NO_OP`.
- ESCP, Safety, HITL, Final Gate, and full-verifier correctness are trusted boundaries. A-CHAM checks their outputs and ordering but does not prove their internal algorithms.
- Property evidence is finite testing, differential testing, and proof sketches. It is not a machine-checked proof for arbitrary graphs or event streams.
- Exact CP-SAT scaling is bounded by configured time and instance size. Large instances must use the deterministic scalable solver and report any optimality gap.
- Selective verification safety is implemented and differentially checked. Efficiency numbers in this reproduction are diagnostic only; no formal benchmark or performance claim is made.
- Static cut projection is exact for Boolean AND/OR/NOT and k-of-n thresholds. General numeric predicates remain explicitly bounded-conservative.
- Hypothesis was not installed in the frozen environment; exhaustive finite truth tables and deterministic generated cases were used instead.
