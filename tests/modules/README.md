# Module tests

This directory stores module-level tests.

## Structure rule

Module-specific tests must live in their own folder:

```text
tests/modules/<module_name>/
```

The root of `tests/modules/` should contain only module-internal tests or
small module-suite tests that do not run the full pipeline. Cross-module and
full-pipeline contract tests belong under `tests/integration/`.

## Current folders

```text
brain_router/
```

Tests for the Safety-Aware Fire Emergency Router / SAFE-Router module.

```text
test_response_composer_supervisor.py
test_semantic_adapter.py
test_static_refresh_workflow.py
test_static_source_quality.py
test_static_update_discovered_sources.py
```

Root-level files here are direct module tests. They should not import
legacy pipeline shims; use `fire_agent_demo.pipeline` only when a full-pipeline
contract is intentionally under test.

## Review guideline

When reviewing a single module, open that module's folder first and read its README before inspecting individual test files.
