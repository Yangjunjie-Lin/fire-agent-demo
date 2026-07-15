# Single-LLM Boundary Audit

| Field | Result |
|---|---|
| Validated source HEAD | `aaac73da8ca316d5ac8267d98a6f153db2aafcd7` |
| Branch | `codex/refactor/single-llm-supervisor-v1` |
| Ahead / behind `origin/main` | `ahead 6 / behind 0` |
| Worktree clean during preflight | `true` |
| Full pytest | `890 passed / 8 skipped / 0 failed` |
| Timestamp UTC | `2026-07-15T08:45:47.553575+00:00` |
| Allowed runtime caller | `agent_brain` |
| Static repository scan | passed |
| Runtime trace audit | passed |
| Forbidden import tests | passed |
| Observed violations | none |
| Real provider calls made | none |

## Static boundary

The repository-wide AST/text scanner permits provider/client integration only
in `src/fire_agent_demo/llm/client.py` and
`src/fire_agent_demo/agent/llm_brain.py`. Input, routing, assessment,
composition, supervision, Safety, HITL, knowledge, and resource packages are
rejected if they import a provider client, reference a known model endpoint, or
read a provider API-key variable. The architecture test suite also checks the
runtime caller allowlist.

## Runtime boundary

- Deterministic canonical smoke: `llm_call_count=0`, no callers.
- `llm_mock` canonical smoke: `llm_call_count=1`, callers exactly
  `['agent_brain']`, boundary status `passed`.
- Model-generated `llm_situation_assessment` is audit-only; deterministic
  Safety, HITL, Composer, and Final Gate code does not read it as incident fact.
- A forbidden caller is recorded first with `attempted=true` and
  `allowed=false`, then raises a boundary violation; Supervisor reports
  `failed_closed` and `llm_boundary_status=violated`.
- The 300-case Agent Brain comparison reported boundary violation count and
  rate equal to zero for every arm.

The mock evaluation exercises the production schema, semantic validator, and
deterministic merger without constructing a paid provider client or making a
network request.
