# Proof Commitments

`ProofCommitment` uses a closed planning vocabulary: action preconditions, causal/evidence support, authority/HITL binding, safety/fallback/release assumptions, dispatch tokens, progress/deadline and handoff obligations.

Semantic identities are separate optional fields for subject, supporter, evidence source, authority, human approval and release episode. Typed dependencies target exactly one commitment or proof node. Proof-field partitions (`mutable_fields`, `bound_fields`, `consumed_fields`, `discharged_fields`) are disjoint; future-readable and future-mutable interfaces are explicit.

Arbitrary Boolean commitment bits and arbitrary Python objects are rejected. An adapter may preserve an unknown lifecycle as `null` in full history, but PCF compilation rejects it.
