# Evaluation and Artifact Freeze

## Role

The evaluation control plane is **outside** the online assistive pipeline. It never
becomes an action authority, risk authority, or release authority.

## Responsibilities

- FireAgent-Bench case loading and prediction export
- Offline metric computation and report generation
- Artifact freeze / reproducibility manifests
- External judge adapters (disabled in development gates)
- Assurance benchmark, attack, metamorphic, and ablation runners

## Boundaries

- Online pipeline stages must not import evaluation runners as authority
- `paid_api_calls` remain `0` in development gates
- External judges are optional and fail closed when unavailable
- Evaluation fixtures are development fixtures, not firefighter-expert Gold

## Primary packages

- `fire_agent_demo.control_planes.evaluation`
- `scripts/evaluation/`
- `benchmarks/`

## Related

See `docs/en/05-evaluation-and-reproducibility.md` for the operator-facing guide.
