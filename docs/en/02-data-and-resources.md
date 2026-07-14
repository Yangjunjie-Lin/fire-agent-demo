# Data and Resources

Index for the local, traceable data foundation. Detailed English notes: [`02-data-foundation.md`](02-data-foundation.md). Chinese: [`../zh-CN/02-数据与资源基础.md`](../zh-CN/02-数据与资源基础.md). Repo data map: [`../../data/README.md`](../../data/README.md).

```text
data/raw/ → data/interim/ → data/processed/{4A,4B,4C} → data/examples/ → data/runtime/
```

Controlled static refresh: `scripts/modules/02_run_static_knowledge_refresh.py`.  
Benchmark cases: `benchmarks/fireagent_bench_v1/cases/`.

## Experiment resource configuration (control plane)

Formal experiments pin 4A/4B corpora and runtime parameters via **Resource Bundle** (`configs/resources/`) and **Runtime Config** (`configs/runtime/`). These are not online decision modules. Batch runs, sharding, resume, and resource comparison: [`07-resource-configuration-and-large-scale-experiments.md`](07-resource-configuration-and-large-scale-experiments.md).
