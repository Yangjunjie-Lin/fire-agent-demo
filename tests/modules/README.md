# Module tests

This directory stores module-level tests.

## Structure rule

Module-specific tests must live in their own folder:

```text
tests/modules/<module_name>/
```

The root of `tests/modules/` should only contain cross-module contract tests or high-level module-suite files.

## Current folders

```text
brain_router/
```

Tests for the Safety-Aware Fire Emergency Router / SAFE-Router module.

```text
test_module_contracts.py
```

Cross-module contract test for the full prototype pipeline. This file is intentionally kept at the root because it checks module interoperability rather than one module's internal behavior.

## Review guideline

When reviewing a single module, open that module's folder first and read its README before inspecting individual test files.
