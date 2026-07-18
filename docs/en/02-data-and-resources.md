# Data and Resources

Canonical index for the local, traceable data foundation. Chinese equivalent: [`../zh-CN/02-数据与资源基础.md`](../zh-CN/02-数据与资源基础.md). Repository data map: [`../../data/README.md`](../../data/README.md).

```text
data/raw/ → data/interim/ → data/processed/{Normative Rule Context,Knowledge-Evidence Context,Operational State Context} → data/examples/ → data/runtime/
```

Controlled static refresh: `scripts/modules/02_run_static_knowledge_refresh.py`.  
Benchmark cases: `benchmarks/fireagent_bench_v1/cases/`.

## Experiment resource configuration (control plane)

Formal experiments pin Normative Rule / Knowledge-Evidence corpora and runtime parameters via **Resource Bundle** (`configs/resources/`) and **Runtime Config** (`configs/runtime/`). These are not online decision modules. Batch runs, sharding, resume, and resource comparison: [`07-resource-configuration-and-large-scale-experiments.md`](07-resource-configuration-and-large-scale-experiments.md).
