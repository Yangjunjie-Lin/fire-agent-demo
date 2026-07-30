# Verification Cache Semantics v1

## Key and entry

The versioned key contains target type, action semantic fingerprint, dependency
closure hash, snapshot compatibility hash, verifier name/version, policy bundle,
resource bundle, action catalog, confirmation context and plan-ordering context.
The v2 `VerificationCacheEntry` stores the same fields, source certificate
hash/status, validity interval, semantic key, schema/version and invalidation
metadata. Display text and database IDs are not authority inputs.

## Lookup states

`raw_cache_hit` only means a row was found. It becomes `accepted_cache_hit` only
after expiry, source certificate, semantic context, authority versions and
`REUSE_ALLOWED` policy checks pass. Otherwise it is a rejected hit with one of
`EXPIRED`, `INVALIDATED`, `VERSION_MISMATCH`, `CONTEXT_MISMATCH` or
`REVOKED_SOURCE`; absent rows are misses. Invalid or incomplete results cannot
be inserted.

## Invalidation and persistence

Prompt 6 invalidation, source revocation, dependency/version/order/context
changes and expiry invalidate the candidate. Cache rows are optimization data,
not release authority. The existing assurance store migration 007 adds v2
columns, semantic indexes, decision tables and immutable history. Cache write
failure does not authorize a result and is handled as a cache miss; run and
certificate persistence remains transactional.

## Safety boundary

Cache cannot skip ESCP, Safety, HITL or Final Gate. Full Oracle does not read
cache or incremental output. The cache is local/offline and contains no secrets
or paid-service response.
