# Canonicalization

Canonicalization ignores JSON whitespace and mapping insertion order; declared set-like collections; raw proof-node numbering; derivation ordering; declared local-variable alpha names; declared SAT/Tseitin auxiliary names; and excluded audit-log positions. Proof-node canonical IDs derive recursively from typed semantic content and dependency signatures, never input order.

It preserves action/step/causal supporter, evidence source, authority, human approval and release episode identities; commitment type/lifecycle and consumed fields; dispatch-token version; future-readable/future-mutable interfaces; and typed dependencies.

The implementation stores `canonicalization_version`, `canonical_form`, and SHA-256 `canonical_hash`. Tests establish `Can(Can(F)) = Can(F)` for the implemented representation and exercise encoding invariance and identity sensitivity. This is not a minimality or full-abstraction proof.
