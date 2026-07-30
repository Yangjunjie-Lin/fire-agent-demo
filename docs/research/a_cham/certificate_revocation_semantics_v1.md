# Certificate Revocation Semantics v1

## Dispositions

Prompt 6 classifies every existing certificate exactly once:

| Disposition | Meaning |
| --- | --- |
| `REVOKE` | critical invalid dependency, lost proof path, invalid hard obligation/Action, active hard block, expired required confirmation, incompatible critical resource, or failed release prerequisite |
| `PRESERVE` | outside the event closure with unchanged status, versions, snapshot, policy/resource/verifier identity, order and completeness assumption |
| `RECHECK_REQUIRED` | UNKNOWN/CONFLICTED dependency, ambiguous compatibility/scope, or incomplete dependency assumption; never release eligible |
| `ALREADY_REVOKED` | immutable historical revocation already exists |
| `INCOMPLETE` | certificate was not VERIFIED at issue time |

An OR branch loss is not sufficient to revoke while an explicitly equivalent
alternative remains VALID. Preservation is an output for later Prompt 9; Prompt
6 does not reuse a cache, skip a verifier or issue a certificate.

## One-way service

`CertificateRevocationService` accepts only an existing certificate, admitted
event ID, non-empty reason codes, UTC revocation time and propagation run ID.
It changes verification to REVOKED, eligibility to WITHHELD and appends a
source-preserving reason. Agent Brain/model issuers cannot exercise revocation
authority. Re-revoking an already revoked object is idempotent; clearing or
overwriting revocation is forbidden.

SQLite permits only the one-way certificate update and stores an immutable
`certificate_revocations` row. The same transaction stores graph-after,
invalidation run, object changes and AssuranceEvents. Any injected failure at
graph, changes, revocations or events rolls back all writes and leaves issuance
history unchanged.

## Release lifecycle

Historical Final Gate output is never edited. `invalidation_runs` records
`release_before` and `release_after`, and
`InvalidationService.current_release_eligibility` queries the latest immutable
lifecycle run. A revoked/recheck plan certificate, critical UNKNOWN/CONFLICTED,
hard block, expired confirmation or unsatisfied completeness assumption forces
current eligibility false. No planner is started.

The service emits the frozen lifecycle events including
`CERTIFICATE_REVOKED`, `CERTIFICATE_PRESERVED`,
`CERTIFICATE_RECHECK_REQUIRED`, `PLAN_RELEASE_REVOKED` and run start/end. It
never emits repair, mode-selection or reissue events.

## Reissue boundary

A revoked certificate cannot return to VERIFIED. Recovery belongs to a later
full/relevant verification and must create a new certificate identity. Prompt 6
does not automatically reissue, repair, select a mode or alter verification
cache entries.
