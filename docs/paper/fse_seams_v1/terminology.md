# Terminology

| Term | Frozen meaning |
| --- | --- |
| ACTAH | Action-Centered Temporal Assurance Hypergraph over declared structured dependencies. |
| A-CHAM | Assurance maintenance chain combining invalidation, mode selection, repair, re-verification, and certificate lifecycle. |
| Admitted event | Versioned change accepted by the closed event/authority contract. |
| UNKNOWN | Required information is absent or cannot be established; never treated as valid. |
| INVALID | Available information violates a declared rule, state, temporal, or authority condition. |
| CONFLICTED | Authoritative inputs disagree; handled fail-closed until resolved. |
| Hard block | A condition that prohibits release/action irrespective of optimization cost. |
| NO_OP | No assurance-relevant change requires plan modification; release still requires current valid assurance. |
| LOCAL_REPAIR | A bounded change can restore assurance while preserving unaffected plan structure. |
| GLOBAL_REPLAN | Local repair is insufficient; the plan structure must be recomputed within the catalog. |
| IMMEDIATE_SAFE_BLOCK | Release/action is denied immediately because a hard or unresolved critical condition prevents safe continuation. |
| MARP | Minimum Assurance Restoration Problem over the frozen action catalog and compiled obligations. |
| Selective re-verification | Recheck affected proof fragments and reuse only context/version-eligible fragments. |
| Certificate re-issuance | Creation of a new versioned assurance certificate after all implemented authorities pass; never mutation of a revoked certificate. |
| Expert Gold | Adjudicated human labels produced after independent annotation; it does not exist in Phase A. |
