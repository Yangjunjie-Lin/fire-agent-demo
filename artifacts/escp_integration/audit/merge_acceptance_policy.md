# Development merge acceptance policy

Development merge evidence requires a clean checkout of the tested commit,
zero pytest failures and errors, a matching JUnit commit property, a validated
manifest and versioned lineage hash, complete 42 by 3 causal smoke execution,
zero switch violations, completed split metrics, and robustness evidence with
no unsafe, forbidden-action, fabricated-citation, or stale/conflicting-state
release.

Active runtime code must use ESCP naming and `outputs/escp_integration/`.
Compatibility and historical ESPC references are allowed only when explicitly
classified. Generated runtime artifacts must not be tracked.

Remote readiness additionally requires all workflow jobs for the current
checkout SHA to complete successfully and the merge-readiness artifact to be
available. A local-only run remains conditional.

The full 42 by 300 matrix is not a development-merge blocker, but its absence
keeps formal eligibility and paper eligibility false.
