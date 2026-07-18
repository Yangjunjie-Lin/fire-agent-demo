# Architecture Consolidation Outputs

This directory retains only durable consolidation summaries.

- `summary.json` — gate metrics snapshot
- `final_migration_summary.json` — slim migration metrics contract (head-agnostic)
- `residual_issues.json` — residual tracking

Full regenerable evidence is produced in CI and uploaded as the
`architecture-consolidation-<sha>` artifact:

- `final_migration_manifest.json`
- `test_migration_manifest.json`
- `behavior_equivalence.json`
- `architecture_report.json`
- `naming_report.json`
- `documentation_content_report.json`
- `baseline/` (restored from frozen history for equivalence)

Legacy path `outputs/architecture_convergence_m4/` is not tracked.
