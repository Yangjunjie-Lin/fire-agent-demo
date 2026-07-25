# Research Contract

The machine source of truth is `configs/research/a_cham_v13/research_contract_v13.yaml`, validated against a Draft 2020-12 schema with unknown fields rejected. The central object is the Proof-Commitment Frontier, with ACTAH Full Certification History as source semantics.

All seven theorem targets are fixed to `TARGET_NOT_PROVED`. The validator rejects schema drift, `PROVED`, missing frozen assumptions, missing kill criteria, and changes to the central object/source/target names. The contract intentionally contains no experiment results.

Run `python scripts/research/validate_a_cham_v13_contract.py` from the repository root.
