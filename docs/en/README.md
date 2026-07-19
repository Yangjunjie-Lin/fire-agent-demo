# English Documentation Index

The eight documents below are the canonical English project narrative. The Chinese set under `docs/zh-CN/` is structurally equivalent.

| Order | Document | Purpose |
| --- | --- | --- |
| 0 | [Project Overview](00-project-overview.md) | purpose, scope, and fixed safety boundaries |
| 1 | [System Architecture](01-system-architecture.md) | authority chain, physical layers, and invariants |
| 2 | [Data and Resources](02-data-and-resources.md) | data/resource lifecycle and offline control plane |
| 3 | [Module-to-Code Map](03-module-code-map.md) | exact packages, public entries, contracts, tests, schemas, and configs |
| 4 | [Running and Testing](04-running-and-testing.md) | canonical CLI and validation commands |
| 5 | [Evaluation and Reproducibility](05-evaluation-and-reproducibility.md) | assurance, benchmark, baseline, and claim boundaries |
| 6 | [Demo and Presentation Guide](06-demo-and-presentation-guide.md) | safe offline demonstrations |
| 7 | [Resource Configuration and Large-Scale Experiments](07-resource-configuration-and-large-scale-experiments.md) | resource bundles, runtime configuration, and offline experiments |

Detailed evaluation protocols remain under [evaluation/](evaluation/fireagent_bench/README.md). Technical design notes live under [`../design/`](../design/) and control-plane notes under [`../control-planes/`](../control-planes/). Historical architecture evolution is summarized only in [`../research/architecture-evolution-history.md`](../research/architecture-evolution-history.md).

Evaluation plane ownership: [`../design/three-evaluation-planes.md`](../design/three-evaluation-planes.md).
Live model integration design: [`../design/live-model-integration.md`](../design/live-model-integration.md).

The project does not train or fine-tune foundation language models. `real_world_execution_allowed=false`, `allow_persist=false`, and development gates use `paid_api_calls=0`.
