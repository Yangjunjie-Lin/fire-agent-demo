# Integration tests

This directory stores cross-module and full-pipeline integration tests.

Use this directory for tests that intentionally call `run_full_pipeline()` or
validate how module outputs are handed to downstream modules. Do not place these
tests under `tests/modules/`, because module tests should remain focused on
module-internal behavior.

Current entry points:

```text
test_integration_layers.py
test_module_contracts.py
```

Review guideline:

1. Use `tests/modules/` for single-module behavior.
2. Use `tests/integration/` for module interoperability and full-pipeline
   contract checks.
3. Use `tests/evaluation/` for metric-producing evaluators and generated result
   contracts.
