# Graph Projection Validation

Validated source HEAD: `eb79b82a3225ddf88ae817526ea8c421db1b8fc7`

- `all`, lineage, rule-evidence, review, experiment, quality, and each Bundle graph are independently generated, truncated, Schema-validated, hashed, saved, and embedded in one offline explorer.
- The browser uses no runtime `fetch()` and no CDN.
- Quality view contains issue nodes and `HAS_QUALITY_ISSUE` edges; the validated capped view contained 500 nodes and 86 edges.
- Seed-aware truncation retains requested roots and Bundle seeds, prioritizes direct neighbors/BFS distance, and then uses stable IDs.
- 4C schemas, fields, example snapshots, and dynamic policies are indexed.
- Human reviewer/decision, explicit FreezeSnapshot, experiment, report, and deterministic Action Catalog projections are indexed.
- Rule-to-action and safety-constraint-to-action edges require explicit action IDs; free text never creates a strong edge.

Focused graph / 4C / Freeze result: `7 passed`.

Canonical SHAs are recorded in `control_plane_freeze_status.md` and the generated offline site manifest.
