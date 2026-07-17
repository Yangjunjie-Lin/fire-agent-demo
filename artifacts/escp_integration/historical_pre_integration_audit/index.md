# Historical pre-integration audit archive

This directory contains the superseded Markdown audit and report files moved
from their former active paths. Their claims are historical and must not be
treated as facts about the current integration. The original bytes are kept
under `historical_pre_integration_audit/artifacts/...`, and remain reachable
from the parent history with:

```text
git show 9797503f7634c53ad1a0fb4f689021f85c61b302:<original-path>
```

| Git blob | Original historical path |
|---|---|
| `61d2051ad1b9e9d7e490ebe3ff5292ef98e117b8` | `artifacts/espc_final_repair/audit/current_state.md` |
| `a9b9868753fac8dc1ee100469dc3b38c452b8640` | `artifacts/espc_final_repair/audit/execution_plan.md` |
| `503ab0a6bd696450839f096bfda665fea4e8abce` | `artifacts/espc_final_repair/audit/unresolved_gap_matrix.md` |
| `30da0594d8f57fac748cfc98226cf1eb9127dfbb` | `artifacts/espc_repair/audit/branch_divergence.md` |
| `cf18efdbe9266800eabc9915456fbf10048cb637` | `artifacts/espc_repair/audit/current_branch_audit.md` |
| `ac7f6899ae07a281657ac156d6835f74e54eede7` | `artifacts/espc_repair/audit/repair_plan.md` |
| `0c161c8317bd909d2d742e0dea627a8bdf84d348` | `artifacts/espc_repair/implementation/espc_control_flow.md` |
| `d16e6b7b65e6312bebd2b1d253bf59b956841217` | `artifacts/espc_repair/implementation/proof_verification.md` |
| `72969e6d5aa76b325da404828c0f81d7d43ae2b8` | `artifacts/espc_repair/implementation/retrieval_integration.md` |
| `218d249e3dc8d47fa7f50af931fb38df4d0124fa` | `artifacts/espc_repair/implementation/temporal_integration.md` |
| `c48d4740effe34d874d08ca918eef1c22718c23c` | `artifacts/espc_upgrade/audit/current_state_audit.md` |
| `a21c701ca94f260d48363dec86afad7236bb5364` | `artifacts/espc_upgrade/audit/implementation_plan.md` |
| `59375b418d9046ec462836d7b0b4734d97bcaaad` | `artifacts/espc_upgrade/reports/4a_rule_layer_report.md` |
| `d70e9129bf812eb4aee69714cd3bd0cd7db97ffe` | `artifacts/espc_upgrade/reports/4b_retrieval_report.md` |
| `e23112682d355fdeb133071eece3f03a886f6a9b` | `artifacts/espc_upgrade/reports/4c_temporal_state_report.md` |
| `4d02bbc0f16a3a9e63c0e2e676e062a95df6d1a3` | `artifacts/espc_upgrade/reports/espc_agent_brain_report.md` |
| `3d7c929ae3e50257cc103d138bb68412dcc273a8` | `artifacts/espc_upgrade/reports/final_implementation_summary.md` |
| `2d6972720de7449549c65164a26ca285b25cdec1` | `artifacts/espc_upgrade/reports/limitations.md` |
| `aa4d50d8d6c10fcf0e7520ee15c54f5268cf2212` | `artifacts/espc_upgrade/reports/safety_invariant_report.md` |

Historical generated JSON, JUnit, checkpoints, and manifests are intentionally
not kept in the active tree. They remain in Git history but are not valid
evidence for the current integration HEAD. Twenty-five historical Markdown
documents are retained directly in this archive.
