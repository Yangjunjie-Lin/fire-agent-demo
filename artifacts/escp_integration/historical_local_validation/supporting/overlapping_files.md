Status: historical_pre_commit_local_validation

# Overlapping file analysis

The equivalent three-commit ranges overlap in the following active areas:

- CI and repository policy: `.github/workflows/python-tests.yml`, `.gitignore`.
- Runtime/config/schema: `configs/retrieval/hybrid_v2.yaml`,
  `configs/runtime/default_v1.yaml`, Atomic Rule and Dynamic State schemas.
- Authority path: `agent/evidence_registry.py`,
  `agent/execution_controller.py`, `agent/safety_checker.py`,
  `pipeline/orchestrator.py`, `pipeline/stage_contracts.py`.
- 4A/4B/4C: `knowledge/rule_matcher.py`,
  `knowledge/evidence_retriever.py`, `tools/tool_runner.py`,
  `dynamic_state/`, `rules/`, and `retrieval/`.
- Evaluation: Gold Adapter, metrics, scenario matrix, ablation runner,
  robustness, reproducibility, resource, retrieval, and rule tests.

Completion-only files are the canonical `agent/escp/` package, ESCP evaluation
package and scripts, renamed configs, compatibility alias, new completion
tests, split capability reporting, provider validation, and runtime-only
artifact generation.

The high-conflict files were compared as three views:

1. `origin/develop:<file>`;
2. `origin/codex/escp-completion:<file>`;
3. the local integration worktree.

Develop safety fixes and interface upgrades remain authoritative. Completion
functionality is retained only where it does not create a second execution
path or weaken deterministic gates.
