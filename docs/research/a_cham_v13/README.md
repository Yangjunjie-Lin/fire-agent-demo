# A-CHAM v13 Batch 1

This directory documents the PCF representation foundation and machine-checkable research contract. It is not a claim that the v13 research program is complete.

Batch 1 supplies strict full-history, residual-plan, proof-commitment, release-episode and PCF representations; a closed four-state lifecycle; deterministic canonicalization; conservative ACTAH adapters; read-only shadow diagnostics; schemas, CLIs and CI.

Batch 2 must define the continuation language and explicit impact semantics needed to implement and test `Rel(H)`. Later work must separately address full abstraction, necessity/minimality, minimax continuation value, compression/lower bounds and width/FPT. None is proved here.

Start with `00_current_to_pcf_gap_audit.md`, then read the numbered contracts and limitations. Validate the research contract with `python scripts/research/validate_a_cham_v13_contract.py`.
