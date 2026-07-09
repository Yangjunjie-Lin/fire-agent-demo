# Stable result artifacts

This directory is the canonical machine-readable output location for
FireAgent-Bench v1. Generated predictions preserve full traces; evaluation
files contain per-case metrics, safety diagnostics, and breakdowns.

`evidence_asset_validation.json` reports structural ID, provenance, freshness,
taxonomy, action-support, and citation-integrity coverage. These are contract
quality metrics, not evidence relevance or operational-accuracy claims.

Committed mock artifacts are reproducible offline snapshots. API-mode outputs
must be named separately and must record model/provider configuration. No
artifact may contain an API key or authorize real-world execution.

Historical results remain under `tests/evaluation/data/` and are not rewritten.
