# PCF Representation

`ProofCommitmentFrontier` contains state/plan/release projections, selected commitments, a selected proof subgraph, environment interface, canonical form/hash, selection provenance and schema versions.

Batch 1 performs no relevance inference. `compile_explicit_pcf` requires `EXPLICIT_FIXTURE`, `MANUAL_RESEARCH_SPEC` or `SHADOW_UNTRUSTED` selection provenance. No selection yields `PCF_NOT_COMPILED`; dangling selections fail closed. `FUTURE_COMPILER` is present in the research vocabulary but cannot be instantiated in Batch 1.

Selecting every ACTAH node is neither a default nor evidence of minimality. Hash equality establishes equality of this canonical representation only, not release equivalence or continuation equivalence.
