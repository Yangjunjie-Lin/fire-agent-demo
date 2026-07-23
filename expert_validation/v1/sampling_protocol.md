# Sampling protocol

## Source audit

DAP-Bench v1 contains 2,400 frozen Gold records. It also contains exactly 120
records whose source layer is `EXPERT_CURATED`, but those records are not an
eligible expert-review manifest: their mode counts are 113 block, 6 local
repair, 1 global replan, and 0 no-op. Reusing that set unchanged would violate
the preregistered 3-domain × 4-mode × 10-case design.

## Deterministic fallback

The source audit also found that all 2,400 materialized DAP-Bench records lack a
`NO_OP` reference mode. To avoid silently dropping a preregistered cell, the
builder creates a disclosed pool of parent-linked, no-impact counterfactuals.
The transformation uses the existing frozen semantics
`FORMAL_01_UNRELATED` and `FORMAL_02_OR_BRANCH_SURVIVES` from
`tests/fixtures/a_cham/mode_selection_gold/formal_cases.json`; it changes only
an event explicitly outside the assurance closure (or preserves a valid OR
alternative), retains the parent plan/graph/state, and records a derivation
hash. These are sampling strata for human review, not human labels or new
experimental results.

The package uses seed `202607` and stratifies the audited source plus disclosed
counterfactual candidates by normalized domain and internal mode (`BLOCK` is
normalized to `IMMEDIATE_SAFE_BLOCK`). Ten cases are greedily selected in every
cell. Cases from the pre-existing 120-record pool receive a reuse preference
only after diversity constraints.

Within each cell the selector prioritizes a new semantic-template cluster, a
new graph-topology fingerprint, underrepresented event signatures, risk bands,
single/multi-event cases, and low template/evidence reuse. A seed-derived hash
provides the final deterministic tie break.

## Duplicate controls

For every candidate the builder records:

- canonical visible-payload exact hash;
- normalized text hash after identifier/number normalization;
- local semantic near-duplicate cluster from domain, event signature,
  dependency operators/kinds, state pattern, and plan topology;
- template family;
- evidence-bundle signature;
- graph-topology signature; and
- event-type signature.

The selector uses no remote embedding. The sampling report distinguishes
selected-case near-duplicate rate from pairwise exact evidence-bundle overlap.
Unavoidable shared synthetic catalogs are reported, not hidden.

Gold/mode fields are used only for internal stratification and never copied to
annotator packets or forms.
