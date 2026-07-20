# Controlled Resource Refresh

## Role

Controlled resource refresh is an **offline** control plane. It rebuilds indexes and
projections from authoritative resource files without granting online action authority.

## Responsibilities

- Offline knowledge foundation rebuilds
- Static knowledge refresh dry-runs and controlled writes
- Fingerprint checks against resource bundles
- Explicit operator confirmation before mutating processed assets

## Safety invariants

- `real_world_execution_allowed=false`
- `allow_persist=false` unless an offline operator explicitly opts in through the
  resource-admin / refresh CLI
- Online scenario execution never triggers automatic ingestion
- Refresh outputs are rebuildable projections; authoritative files remain source of truth

## Primary packages

- `fire_agent_demo.control_planes.resource_refresh`
- `scripts/modules/01_run_offline_knowledge_foundation.py`
- `scripts/modules/02_run_static_knowledge_refresh.py`

## Related

See `docs/control-planes/resource-administration.md` for the broader administration plane.
