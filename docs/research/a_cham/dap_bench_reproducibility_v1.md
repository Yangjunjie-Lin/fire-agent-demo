# Reproducibility v1

Environment: Python 3.12, repository-local dependencies, no network and no paid API. The seed schedule, generator config, model/solver config, and checksums are frozen under `benchmarks/dap_bench/releases/v1/`.

Commands:

```bash
python -m benchmarks.dap_bench.runners.run --config smoke
python -m benchmarks.dap_bench.runners.run --config formal
python -m benchmarks.dap_bench.runners.run --config full_internal
python -m benchmarks.dap_bench.evaluators.evaluate --run-dir artifacts/dap_bench/runs/<RUN_ID>
python -m benchmarks.dap_bench.reports.generate --run-dir artifacts/dap_bench/runs/<RUN_ID> --output artifacts/dap_bench/reports/<REPORT_ID>
```

Each run creates a new immutable directory with run manifest, predictions, errors, checksums, environment, raw metrics, summary metrics, statistics, and reports. A clean environment can regenerate formal data from the seed/config manifest; hidden labels are never required by the prediction command.
