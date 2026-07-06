# Evaluation data

This directory stores module-specific evaluation data.

## Structure rule

Each module owns one folder:

```text
tests/evaluation/data/<module_name>/
```

Each module folder must include a README explaining:

```text
reference data
result files
schemas
quality targets
how to run the matching evaluation script
how to review the outputs
```

## Current module folders

```text
brain_router/
```

Evaluation data for SAFE-Router / Safety-Aware Fire Emergency Router.

## Review guideline

Do not place module-specific reference cases directly under this root. Put them inside the corresponding module folder.
