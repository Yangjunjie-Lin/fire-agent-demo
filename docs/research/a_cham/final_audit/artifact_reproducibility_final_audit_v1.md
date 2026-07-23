# Artifact Reproducibility Final Audit v1

## Environment

- OS: Windows 11 build `10.0.26200.0`.
- Python: 3.12.6; SQLite: 3.45.3; pytest 8.3.3; OR-Tools 9.15.6755;
  PyYAML 6.0.2; Ruff 0.15.21.
- Runtime defaults and DAP-Bench configs set `real_world_execution_allowed=false`,
  `allow_persist=false`, and paid API false.
- No install metadata is present; direct A-CHAM scripts need `PYTHONPATH=src;.`
  (pytest and CI already configure this). DAP-Bench module entrypoints run from
  the repository root without a paid/network service.

## Commands and evidence

| Command | Exit / result | Duration | Artifact |
| --- | --- | ---: | --- |
| `pytest -q` with `FIRE_AGENT_E2E_NETWORK_LLM_DISABLED=1` | 0; 2022 passed, 8 skipped, 6 warnings | 589.03 s | pytest session output |
| `pytest -q tests/assurance ...` | 0; 487 passed | 172.33 s | pytest session output |
| persistence subset | 0; 45 passed | 14.33 s | migration/repository fixtures |
| `python scripts/dap_bench/check_leakage.py` | 0; 2400 valid, hidden/exact/gold/path leakage 0 | 13.1 s | JSON stdout |
| `python scripts/dap_bench/check_artifacts.py` | 0; manifest file count 792 after all audit reruns | 1.2 s | `artifacts/dap_bench/artifact_checksum_manifest.json` |
| `python -m benchmarks.dap_bench.runners.run --config formal` | 0; four 1200-case method runs, errors/timeouts 0 | 44.2 s | immutable run dirs |
| formal A-CHAM evaluator | 0; 1200/1200 scored, all safety gates pass | 5.2 s | run `20260721T190328265766Z-a-cham-formal` |
| architecture checker | 0; all forbidden metrics 0 | 9.3 s | architecture report |
| evaluation-plane checker | 0; all findings 0 | 1.7 s | evaluation report |
| docs/link/content checks | 0; broken/drift/missing counts 0 | <1 s | maintenance reports |
| Ruff check/format touched set | 0 | <1 s | source tree |
| `python -m compileall -q src benchmarks scripts` | 0 | <1 s | bytecode check |

## Reproduction limitations

The clean-commit artifact test intentionally skipped one stale commit-bound
registry and one missing optional formal fixture; Windows skipped six symlink
tests. These are recorded by pytest and not counted as passes. The current
workspace now contains the Prompt 11 code/docs changes and fresh immutable run
artifacts, so a future publication freeze must regenerate checksum/commit-bound
manifests on the final committed tree. No result was fabricated or overwritten
to hide these limitations.

Final status: **CONDITIONALLY REPRODUCIBLE**.
