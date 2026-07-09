# Stable result artifacts

This directory is the canonical machine-readable output location for
FireAgent-Bench v1. Generated predictions preserve full traces; evaluation
files contain per-case metrics, safety diagnostics, and breakdowns.

Committed mock artifacts are reproducible offline snapshots. API-mode outputs
must be named separately and must record model/provider configuration. No
artifact may contain an API key or authorize real-world execution.

Historical results remain under `tests/evaluation/data/` and are not rewritten.
