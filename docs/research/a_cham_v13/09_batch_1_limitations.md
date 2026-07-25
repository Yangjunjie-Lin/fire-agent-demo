# Batch 1 Limitations

PCF is currently a representation foundation. `Rel(H)` is not implemented. Full abstraction and canonical minimality are not proved. The continuation-context language, continuation game, minimax MARP value, snapshot-separation construction, exponential compression result, lineage-memory lower bound and width/FPT algorithm are not implemented or proved.

Explicit/manual/shadow selection can be overinclusive or incomplete. Hash equality means equality under canonicalization v1, not legal-release equivalence. Adapter `unknown_fields` expose source gaps and may prevent compilation.

FireAgent is only a case-study substrate. Current shadow output, selective-reverification results, MARP Gold and existing ACTAH experiments cannot serve as evidence for the v13 main theorems. Real-world execution and persistence remain disabled.
