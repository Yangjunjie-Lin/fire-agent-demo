Status: historical_pre_commit_local_validation

# Current branch divergence

`git rev-list --left-right --count
origin/develop...origin/codex/escp-completion` returned:

```text
3  5
```

The common base is
`0990f8d4891fc2be446d2ca7dede8c619c789987`.

`git range-diff` paired the three develop commits with the corresponding
completion commits:

| Develop | Completion | Result |
|---|---|---|
| `8cb7138` | `a8e4609` | patch-equivalent |
| `c92fa04` | `b9d8a92` | patch-equivalent |
| `9797503` | `4ffce8d` | patch-equivalent |

`65ce3f7` is a topology-only main merge in the completion ancestry.
`8d2c724` is the sole completion-only content commit. No completion history
was merged, rebased, or force-pushed.
