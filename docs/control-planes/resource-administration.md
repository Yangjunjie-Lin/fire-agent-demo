# FireAgent Resource Admin Control Plane v1

Resource Admin is an experiment and resource control plane outside the online decision path. It never calls an LLM or Agent Brain, runs formal experiments, controls field systems, or changes pipeline output.

## Authority and architecture

YAML, JSONL, source documents, manifests, and Git are authoritative. SQLite is a disposable, fully rebuildable metadata index. Graph JSON and HTML are generated projections. Only explicit source fields create graph relations; text similarity never creates strong semantic facts.

```mermaid
flowchart LR
  A["Source Files / YAML / JSONL / Manifests"] --> B["Resource Admin Indexer"]
  F["External Freeze Evidence"] --> G["Freeze Indexer"]
  G --> B
  O["Resource Admin Generated Outputs"] -. "excluded from indexing" .-> B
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
- An applied review decision requires both `safety.allow_review_queue_write=true` and explicit `--apply`, plus reviewer and decision. The service enforces the same gate as the CLI, so direct service callers cannot bypass it.
- Review writes are restricted to the exact resolved `.jsonl` paths in `sources.review_queue_paths`. Repository escape, unconfigured in-repository files, directories, wrong extensions, and symbolic-link traversal are rejected.
- An authorized write creates an atomic backup, writes with `fsync` and `os.replace`, validates the read-back and SHA, and records an audit event. Any failed post-write validation atomically restores the original bytes and verifies the restored SHA before returning an error.
- No processed Normative Rule / Knowledge-Evidence mutation, automatic KG rebuild, formal Bundle overwrite, automatic approval, or automatic index rebuild is permitted.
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

The offline site contains Dashboard, Graph Explorer, Review Queue, Bundle Comparison, Quality Report, and Experiment Lineage views. The Graph Explorer embeds independently generated `all`, lineage, rule-evidence, review, experiment, quality, and per-Bundle graph payloads; it does not filter a single globally truncated payload. It has no CDN, runtime fetch, API key, or telemetry dependency.

The default `build-index` reuses an unchanged index after fingerprint verification. It rejects changed sources and requires `--refresh` or `--rebuild`; it never silently clears an existing database. `--rebuild` performs a full deterministic rebuild. `--refresh` first compares fingerprints and either reuses the index (`refresh_no_changes`) or performs a full deterministic refresh; it is not incremental. `--no-cache` is an ephemeral, same-process index and cannot be read by later CLI processes. Timestamps do not participate in index or graph fingerprints.

Asset, relation, graph, dashboard, quality report, Bundle diff, index manifest, and offline-site payloads are validated against the checked-in JSON Schemas on their generation path. Site export uses a staging directory and publishes only after every payload validates, preserving the previous site on failure.

The projection also indexes committed Operational State Context-state schemas, fields, example snapshots and runtime policy descriptors; human reviewer and decision records; explicit freeze evidence; experiment execution class; and the deterministic Action Catalog. Strong relations are created only from explicit identifiers or structured freeze fields. Missing rule-to-action identifiers become quality issues, never guessed edges.

Resource Admin may index freeze evidence produced by other experiment and evaluation modules. It must not index its own generated reports or anything under `outputs/resource_admin/` (including SQLite, offline site, graph, audit, backup, and candidate-Bundle outputs), because doing so would create a self-referential cycle between the source-tree fingerprint and its generated freeze evidence.

Resource files remain authoritative. SQLite is rebuildable. Graph data is a projection. Review Queue controls trust decisions. Resource Bundle controls runtime membership. Git and SHA control reproducibility. The online Agent pipeline remains unchanged.


## Required topic coverage

- Review Queue trust boundary
- rollback
- self-referential indexing prevention
