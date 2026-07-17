# Semantic replay report

The integration used semantic replay rather than merging or cherry-picking the
rebased completion ancestry. The immutable base and source commits are recorded
in `configs/escp/integration_lineage_v1.json`.

Stable patch-ID checks established that `a8e4609`, `b9d8a92`, and `4ffce8d`
were already represented by `8cb7138`, `c92fa04`, and `9797503`,
respectively. Only the completion-specific delta at
`8d2c724476239a715ee6d26929a8e9b3df8de32d` required semantic reconciliation.

The reconciliation preserved develop's routing, risk, safety, HITL, composer,
and Final Gate behavior while inserting ESCP as the sole planning authority
between Agent Brain and Safety Checker. File-level decisions are recorded in
`conflict_resolution_matrix.json`.

This report contains no claim about a current branch head, working tree, test
count, workflow run, or merge readiness.
