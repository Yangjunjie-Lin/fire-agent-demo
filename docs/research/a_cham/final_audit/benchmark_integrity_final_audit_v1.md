# Benchmark Integrity Final Audit v1

## Frozen release

| Item | Audited value | Status |
| --- | --- | --- |
| Version / domains | `dap-bench-v1`; Fire Emergency, Industrial Incident, Data Center Fault | VERIFIED |
| Base scenarios | 100 per domain | VERIFIED |
| Trajectories | 2,400 total: 1,200 formal, 1,080 simulation, 120 curated templates | VERIFIED |
| Per-domain trajectories | 800 each | VERIFIED |
| Hidden final | 480 trajectories (20%) | VERIFIED |
| Adversarial | 1,128 / 2,400 = 0.47 | VERIFIED |
| Gold layers | formal generator/oracle, simulator replay, curated templates | VERIFIED WITH QUALIFICATION |
| Expert review | 0 double annotated, 0 adjudicated, 120 pending | NOT READY |
| Provenance | 100% checksum/source-document completeness in manifest | VERIFIED |
| Regeneration | seed/config generator regeneration 1.0; schema validation 1.0 | VERIFIED |
| Oracle consistency | 0 inconsistencies on materialized release | VERIFIED |
| Method independence | runner receives `method_view()` with no `gold_*`; generator/oracle imports no runtime assurance | METHOD_INDEPENDENT |

## Leakage audit

`python scripts/dap_bench/check_leakage.py` (direct invocation after Prompt 11
bootstrap fix) returned `instances=2400`, `invalid=0`, `hidden_split_contamination=0`,
`exact_duplicate_count=0`, `gold_label_leakage_count=0`,
`prediction_gold_path_leakage_count=0`, topology/event/rule/state overlap counts
0, and exit code 0. The tool reports `near_duplicate_count=2376` and
`evidence_source_overlap_count=2397` as diagnostics; these are not silently
deleted and are not included in the pass predicate. Shared synthetic source
catalog names explain much of the evidence overlap, so cross-domain
generalization remains qualified rather than claimed universal.

The hidden gold file is separate from public projections. The runner checks that
no `gold_*` field crosses its boundary, and the evaluator is a separate process
that reads gold only after predictions exist. No hidden labels, prediction path,
or method output is imported by the generator/oracle.

## Expert and provenance integrity

The annotation protocol, template schema, anonymized annotator fields, and
adjudication API exist and are unit-tested. The release manifest truthfully
records no completed independent double annotation and `agreement=null`; no
Krippendorff alpha, mode agreement, or hard-label agreement is fabricated.

Final status: **VERIFIED for formal/simulation integrity and leakage**; **not
ready for expert-validity claims**.

