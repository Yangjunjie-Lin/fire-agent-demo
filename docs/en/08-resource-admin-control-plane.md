# FireAgent Resource Admin Control Plane v1

Resource Admin is an experiment and resource control plane outside the online decision path. It never calls an LLM or Agent Brain, runs formal experiments, controls field systems, or changes pipeline output.

## Authority and architecture

YAML, JSONL, source documents, manifests, and Git are authoritative. SQLite is a disposable, fully rebuildable metadata index. Graph JSON and HTML are generated projections. Only explicit source fields create graph relations; text similarity never creates strong semantic facts.

```mermaid
flowchart LR
  A["Source Files / YAML / JSONL / Manifests"] --> B["Resource Admin Indexer"]
  B --> C["Rebuildable SQLite Metadata Index"]
  C --> D["Resource Admin Services"]
  D --> E["CLI / Offline HTML"]
```

```mermaid
flowchart LR
  S["Source"] --> C["Chunk"] --> T["Triple"]
  C --> R["Rule"] --> A["Action"]
  B["Bundle"] -->|INCLUDES| R
  X["Experiment"] -->|USES_BUNDLE| B
  X -->|USES_RUNTIME / USES_DATASET| V["Runtime / Dataset"]
```

Dependencies point from `resource_admin` to existing resource loaders/validators, the Review Queue, and experiment manifests. Online `pipeline`, `safe_router`, `agent`, `composition`, and `assessment` modules do not import Resource Admin.

## Trust and safety

- The Review Queue is the sole human trust-decision entry and is read-only by default. Approval only sets `approved_for_ingestion=true`; it does not add an asset to a formal Bundle.
- The existing Resource Bundle validator owns development validity and formal eligibility. Resource Admin displays, but does not recompute, that policy.
- An applied review decision requires explicit `--apply`, reviewer, and decision, then backup, `fsync`, atomic replace, read-back verification, and audit logging.
- No processed 4A/4B mutation, automatic KG rebuild, formal Bundle overwrite, automatic approval, or automatic index rebuild is permitted.
- `real_world_execution_allowed=false` and `allow_runtime_asset_mutation=false` remain invariant.

## Canonical commands

```bash
python scripts/resource_admin/build_resource_index.py --rebuild
python scripts/resource_admin/show_resource_dashboard.py
python scripts/resource_admin/query_resource_graph.py --view bundle --bundle-id fireagent_resources_default_v1 --depth 2 --format json
python scripts/resource_admin/inspect_resource_asset.py --asset-id RULE_0001
python scripts/resource_admin/inspect_resource_impact.py --asset-id CHK_3E995A15B8B2348D --depth 3
python scripts/resource_admin/validate_resource_bundle.py --resource-config configs/resources/default_v1.yaml
python scripts/resource_admin/compare_resource_bundles.py --left configs/resources/default_v1.yaml --right configs/resources/formal_reviewed_v1.yaml
python scripts/resource_admin/export_resource_admin_site.py --output outputs/resource_admin/site
python scripts/resource_admin/01_resource_admin_control_panel.py
```

The unified `python -m fire_agent_demo.resource_admin.cli` entry offers `build-index`, `dashboard`, `assets`, `asset`, `graph`, `impact`, `reviews`, `review-decide`, `bundle-validate`, `bundle-diff`, `candidate-bundle`, `quality`, `experiments`, `export-site`, `fingerprints`, and `validate-control-plane`.

The offline site contains Dashboard, Graph Explorer, Review Queue, Bundle Comparison, Quality Report, and Experiment Lineage views. It has no CDN, network request, API key, or telemetry dependency.

`--rebuild` performs a full rebuild. In v1, `--refresh` is explicitly a full deterministic refresh, not an incremental update. `--no-cache` uses an in-memory index. Timestamps do not participate in index or graph fingerprints.

Resource files remain authoritative. SQLite is rebuildable. Graph data is a projection. Review Queue controls trust decisions. Resource Bundle controls runtime membership. Git and SHA control reproducibility. The online Agent pipeline remains unchanged.
