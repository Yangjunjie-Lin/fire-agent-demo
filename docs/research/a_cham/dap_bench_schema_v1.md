# DAP-Bench Schema v1

The canonical contracts are implemented in `benchmarks/dap_bench/contracts.py` and mirrored by `benchmarks/dap_bench/schemas/`.

`DAPBenchInstance` contains identity, domain/source layer, trajectory lineage, initial snapshot/plan/ACTAH/certificates, ordered events and state delta, separated gold fields, gold-layer provenance, split, topology/event fingerprints, and schema version `dap-bench-instance-v1`. Gold layers are `ORACLE_GOLD`, `EXPERT_GOLD`, `DERIVED_GOLD`, or `UNKNOWN_GOLD`; unknown labels are excluded from hard accuracy.

`DAPBenchPrediction` contains only method output: mode, repair status, affected objects, revoked certificates, re-verification scope, release verdict, explanation/evidence, resource counters, fallback/error, and `dap-bench-prediction-v1`. `DAPBenchResult` contains evaluator-side safety, mode, repair, re-verification, efficiency, taxonomy errors, and `dap-bench-result-v1`.

Every instance has provenance (source layer, generator/annotation version, source documents, rule/evidence/simulator versions, license/privacy, and checksum). Canonical JSON and SHA-256 content checksums make serialization and mutation failures explicit.
