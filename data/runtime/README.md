# Runtime Data

This directory stores local execution records produced while running the demo or
admin workflows.

Examples:

```text
admin_audit_log.jsonl
admin_incidents.jsonl
audit/*.jsonl
```

Runtime records are useful for local traceability, debugging, and presentation
walkthroughs, but they are not stable knowledge assets.

Do not use `data/runtime/` as a source for rules, GraphRAG evidence, KG triples,
scenario matrices, or evaluation reports. Stable demo assets belong under
`data/processed/`; scenario inputs belong under `data/examples/`.

JSONL files in this directory are ignored by git. Keep only this README and the
local `.gitignore` tracked unless a deliberate sample fixture is added later.

