Status: historical_pre_commit_local_validation

# ESCP integration source references

Captured after `git fetch --all --prune` on 2026-07-17 (Asia/Shanghai).

| Fact | Value |
|---|---|
| Current local branch | `codex/escp-completion-integration` |
| Current local HEAD | `9797503f7634c53ad1a0fb4f689021f85c61b302` |
| `origin/main` | `65ce3f737a2e8978e4a5d1af8e98f865f64bacee` |
| `origin/develop` | `9797503f7634c53ad1a0fb4f689021f85c61b302` |
| `origin/codex/escp-completion` | `8d2c724476239a715ee6d26929a8e9b3df8de32d` |
| Merge base | `0990f8d4891fc2be446d2ca7dede8c619c789987` |
| Divergence (`develop...completion`) | develop-only 3; completion-only 5 |
| Current integration worktree | dirty; semantic replay plus local repairs; no unresolved merge entries |
| Open pull requests | none visible through the connected GitHub repository |
| PR-triggered workflow runs for current source SHAs | none |
| Remote CI status for this local integration | `not_executed` |
| Real-world execution | `false` |

The integration HEAD is intentionally still the source develop commit because
the replay is uncommitted. Local test artifacts must therefore record
`repository_state=dirty` and a working-tree diff fingerprint.

The local full-suite JUnit was generated from this dirty integration tree after
the implementation and CI-contract repairs. It records 1,188 tests: 1,180
passed, 0 failed, 0 errors, and 8 skipped.
