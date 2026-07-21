# Expert annotation queue

The v1 queue contains 120 curated templates and zero completed human double-annotated cases. Use `annotation_template.json` independently for annotator A and B, then call the adjudication workflow with a third reviewer. Do not expose predictions or method identity.

Until two annotations and adjudication exist, the affected labels remain `UNKNOWN_GOLD` and are excluded from hard accuracy metrics.
