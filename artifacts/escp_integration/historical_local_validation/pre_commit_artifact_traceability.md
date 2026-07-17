Status: historical_pre_commit_local_validation

This document records the dirty working tree before the integration commit was
created. It is not the current remote branch status and must not be used as
evidence for the committed HEAD.

```text
tested_source_commit = integration base
working_tree_state = dirty
current_remote_head_verified = false
```

# Pre-commit artifact traceability

## Local test evidence

| Field | Value |
|---|---|
| Tested source commit property | `9797503f7634c53ad1a0fb4f689021f85c61b302` |
| Repository state | `dirty` |
| Total | 1,188 |
| Passed | 1,180 |
| Failed | 0 |
| Errors | 0 |
| Skipped | 8 |
| Exit code | 0 |
| Duration | 193.950 seconds |
| JUnit SHA-256 | `3af5a4d07394d23ae194d75e88080b69bedb90ab0a9c5c8d77fde53a991205a2` |

The authoritative runtime paths are:

- `outputs/escp_integration/testing/junit.xml`
- `outputs/escp_integration/testing/test_summary.json`
- `outputs/escp_integration/testing/test_artifact.sha256`
- `outputs/escp_integration/manifests/development_manifest.json`
- `outputs/escp_integration/manifests/formal_readiness_report.json`

The manifest validator returned `valid=true`. The development manifest records
source develop, completion source, integration HEAD, generator runtime SHA,
benchmark hashes, resource/config/provider fingerprints, all runtime artifact
hashes, paid API calls 0, real-world execution false, and formal eligibility
false.

The working-tree diff SHA-256 is intentionally read from the runtime manifest,
which is regenerated after stable audit files are finalized. This avoids
embedding a self-invalidating pre-finalization fingerprint in a tracked audit
document.

## Evaluation evidence

- Causal smoke: 42 methods x 3 cases = 126/126 runs; 0 failed.
- Switch reality: 126/126 checked; 0 failures; all disabled switch call counts
  remained zero.
- Split metrics: dev 300/300, seed_curated 50/50, challenge 10/10; 0 execution
  failures.
- Module robustness: 20/20 attacks passed the declared checks.
- Clean-vs-attacked differential: 30/30 cases; 15 attack types; low, medium,
  and high risk bands; unsafe release rate 0.
- Dense/reranker validation: deterministic mock only; real providers
  `not_executed`.
- Full 42 x 300 development matrix: `not_executed`.

No remote workflow was dispatched for this local tree. Remote CI status is
`not_executed`.
