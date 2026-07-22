# ACTAH Contract

The canonical graph implements `G_t = (V_t, E_t, H_t, τ, σ, α, ρ)`. Ordinary edges are represented by a single-source/single-target `ACTAHHyperedge` with operator `NONE`; logical hyperedges use `AND`, `OR`, `NOT`, or `THRESHOLD`. This representation avoids two inconsistent edge stores.

Nodes, hyperedges, graph snapshots, provenance, `PlanVersion`, and certificates are frozen dataclasses. Validation enforces unique IDs, resolved references, temporal intervals, relation/type compatibility, authority metadata, and `real_world_execution_allowed=false`. Serialization is canonical and graph fingerprints exclude runtime-only timestamps.

The one truth table is `graph/logic.py`. Safety release accepts only `VALID`; `UNKNOWN` and `CONFLICTED` fail closed. A k-of-n threshold is exact when `minimum_count=k`; numeric value thresholds remain conservative in static proof-path analysis.

The versioned interchange schema is `schemas/a_cham_method_v1/actah_graph.schema.json`.
