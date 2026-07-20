# Integration lineage

The immutable machine-readable record is
`configs/escp/integration_lineage_v1.json`.

```text
integration base 9797503f7634c53ad1a0fb4f689021f85c61b302
  + semantic replay of completion-only
    8d2c724476239a715ee6d26929a8e9b3df8de32d
  = ESCP completion integration
```

The strategy was `semantic_replay_on_latest_develop`. Three completion commits
were omitted because their stable Git patch IDs match commits already in the
integration base:

| Completion commit | Develop commit |
|---|---|
| `a8e4609` | `8cb7138` |
| `b9d8a92` | `c92fa04` |
| `4ffce8d` | `9797503` |

These values describe historical provenance. They do not change when develop,
the integration branch, a PR checkout, or a workflow run advances. Runtime
manifests bind the checked-out commit to this record through its SHA-256 hash.
The hash is calculated from canonical parsed JSON, so LF/CRLF checkout
conversion does not change the lineage identity.
