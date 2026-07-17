# Integration lineage

The local integration lineage is:

```text
origin/develop@9797503
  + semantic replay of completion-only 8d2c724
  + authority-chain repairs
  + stage-contract validation
  + current CI/runtime traceability repairs
  = codex/escp-completion-integration (dirty local tree)
```

No commit object from the rebased completion range was cherry-picked. The
three equivalent completion commits were skipped to avoid duplicate history.
The unique commit was replayed by content and then reconciled file by file
against current develop behavior.

Historical Markdown audits were moved under
`artifacts/escp_integration/historical_pre_integration_audit/`. Historical
generated JSON, JUnit, manifests, and checkpoints were removed from the active
tree. Current runtime evidence is generated only under
`outputs/escp_integration/` and is not intended for Git tracking.
