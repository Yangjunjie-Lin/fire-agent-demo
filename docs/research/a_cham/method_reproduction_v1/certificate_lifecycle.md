# Certificate Lifecycle

The method lifecycle states are `ACTIVE`, `REVOKED`, `EXPIRED`, `SUPERSEDED`, `REVERIFICATION_REQUIRED`, and `HITL_PENDING`. They are deterministically projected from the immutable canonical certificate record.

Revocation creates a new frozen record state and is terminal. A revoked certificate cannot be reactivated. Recheck dispositions withhold release and mark the certificate incomplete; subsequent accepted new plans receive new identities. Derived certificates record parent certificate IDs or superseded IDs, reused proof-fragment hashes, re-verification run IDs, verifier versions, and Final Gate references.

`CertificateAuthorityService` manages lifecycle transitions but cannot generate ESCP, Safety, HITL, or Final Gate verdicts.
