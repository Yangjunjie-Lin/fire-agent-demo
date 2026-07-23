# Sound Invalidation

The implementation computes direct matches, then processes a deterministic worklist until no status changes remain. It propagates through dependencies, recomputes logical groups through the shared four-valued truth table, identifies obligations/actions/steps/certificates, and revokes release eligibility.

OR alternatives are preserved: loss of one branch does not affect the target while another verified branch remains. Missing evidence does not become `INVALID`. Transitive impacts are not restricted to directly matched objects.

Certificate dispositions are `REVOKE`, `RECHECK_REQUIRED`, `PRESERVE`, `ALREADY_REVOKED`, or `INCOMPLETE`. Revocation is terminal. Differential tests compare the incremental fixed point with the independent full invalidation oracle.
