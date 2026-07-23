# DAP-Bench v1

DAP-Bench is the offline Dynamic Assurance Planning Benchmark for the frozen A-CHAM research plan. It fixes three domains, three source layers, seven scenario-grouped splits, eleven methods, fourteen ablations, and three isolated evaluation planes.

The method runner receives only `DAPBenchInstance.method_view()`; all `gold_*` fields are absent. Gold is loaded later by the independent evaluator. The package does not enter the production authority path, persist runtime state, perform real-world action, or call a paid API.

```bash
python -m benchmarks.dap_bench.runners.run --config smoke
python -m benchmarks.dap_bench.runners.run --config formal
python -m benchmarks.dap_bench.runners.run --config full_internal
```

The canonical release is under `releases/v1/`, generated data under `data/v1/`, and run artifacts under `artifacts/dap_bench/runs/<run_id>/`.
