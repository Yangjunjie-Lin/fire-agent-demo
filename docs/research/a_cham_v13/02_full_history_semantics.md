# Full Certification History Semantics

`FullCertificationHistory` is an immutable JSON contract containing observable state, residual plan, proof derivation DAG, proof commitments, release contract/episode, a compact audit reference, environment interface, and explicit versions.

The online state stores only `AuditLogReference(log_id, log_hash, start_sequence, end_sequence, external_reference)`. It never copies append-only log entries. Python validation rejects dangling proof, commitment, obligation, plan-step, root and release-episode references. Timestamps require timezones; IDs cannot be empty; tuples serialize deterministically.

An adapter-produced history may be incomplete. Missing release/lifecycle/interface semantics are represented by `null` plus adapter `unknown_fields`, never by an empty ID or invented authority/supporter/approval identity.
