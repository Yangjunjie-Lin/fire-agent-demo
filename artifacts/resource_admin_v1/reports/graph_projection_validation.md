# Graph Projection Validation

- Stable graph node IDs derive from asset type plus stable business ID; no array index, UUID generation, scan order, or object identity is used.
- Stable edge IDs hash the explicit source, relation type, target, and provenance mapping.
- Graph JSON passed `schemas/resource_admin_v1/graph.schema.json` validation.
- Views: all, lineage, rule-evidence, bundle, review, experiment, and quality.
- Filters: root/bundle, review status, layer, asset type, quality severity, depth, and max nodes.
- The all view at `max_nodes=500` deterministically returned 500 nodes and 996 retained edges, set `truncated=true`, and reported 2,116 omitted nodes.
- Canonical graph SHA: `da95c75852cb9e480ffc2713b54fc93a39f1f7b207f9e2d354bae8682c95b261`.
- Offline pages and local JSON projections were generated successfully. External runtime network requests: 0. No CDN, telemetry, or API key is used.

Graph data is a generated projection. No relation is inferred from free-text similarity.
