# Test Status

Machine-recorded status for FireAgent-Bench / firebench-interop-v1 final closure.

| Field | Value |
|---|---|
| HEAD SHA | `3ceefefda21b4e34f22c4dd407685a92f436763f` |
| Branch | `evaluation/benchmark-v1` |
| Source tree clean-at-start (this session audit) | `true` (before local edits) |
| Command | `python -m pytest tests/evaluation/fireagent_bench tests/evaluation/interop tests/evaluation/module_tracks tests/modules/brain_router tests/integration -q` |
| Total / passed / failed / skipped | 228 / 228 / 0 / 0 |
| Duration | ~17.87s |
| Timestamp (UTC) | 2026-07-10T06:14:00Z (approx; post-closure suite) |
| Python | 3.12 |
| pytest | via `python -m pytest` |
| Paid API used | false |
| Real-world execution | false |
| Artifact generation | summary/registry/error analysis/interop closed-book smoke regenerated from evaluation JSON |

## Notes

- Relative to `main`: ahead 23 / behind 1 (report only; no rebase/merge).
- Working tree is dirty with uncommitted closure edits (no commit/push performed).
- Interop smoke: runner whitelist + opaque `FBPUB_*` IDs; Track A conversion; validation; evaluation; comparison marked unrankable without `model_id` / awaiting external predictions.
- Seed Final Strict `0.0000` → error analysis lists **50** strict failures.
- Old mixed-protocol leaderboard marked **STALE / NON-CANONICAL**.
