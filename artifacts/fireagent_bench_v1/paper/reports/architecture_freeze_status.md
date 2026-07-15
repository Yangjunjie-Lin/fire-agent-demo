# Architecture Freeze Status

This report records the clean validation snapshot for the constrained
single-LLM architecture source commit.

| Field | Value |
|---|---|
| Validated source HEAD SHA | `aaac73da8ca316d5ac8267d98a6f153db2aafcd7` |
| Branch | `codex/refactor/single-llm-supervisor-v1` |
| Ahead / behind `origin/main` | `ahead 6 / behind 0` |
| Behind `origin/main` | `0` |
| Worktree clean during formal preflight | `true` |
| Formal freeze allowed | `true` |
| Full pytest | `890 passed / 8 skipped / 0 failed` |
| Timestamp UTC | `2026-07-15T08:45:47.553575+00:00` |
| Real-world execution allowed | `false` |
| Persistence allowed | `false` |

## Canonical pipeline

Deterministic Input Canonicalization → deterministic SAFE-Router → selected
4A/4B/4C execution → deterministic risk/confidence → constrained Agent Brain →
deterministic Safety Checker → deterministic HITL → deterministic Composer →
fail-closed Final Gate.

## Frozen control properties

- Single model caller: `agent_brain`; deterministic mode makes zero model calls.
- Active documentation and artifact commands contain no removed input-LLM,
  post-composer LLM, `--llm-mode`, or `--input-llm-mode` paths.
- Stage contracts validate input canonicalization, incident parsing,
  SAFE-Router, selected module execution, risk assessment, Agent Brain, Safety
  Checker, HITL, deterministic Composer, and Final Gate, plus cross-stage
  invariants.
- `situation_summary` remains deterministic and authoritative.
- `llm_situation_assessment` cannot overwrite structured safety facts.
- Safety Checker revalidates electrical-fire and high-smoke controls using
  deterministic situation fields.
- Stage contracts enforce mandatory action retention in addition to mandatory
  blocks and confirmations; Supervisor fails closed on any violation.
- A blocked Final Gate retains the complete briefing only as audit data and
  exposes no assistive actions or action titles in the user-visible response.
- Supervisor timeout semantics are cooperative cancellation with a grace
  period; Python worker threads are not claimed to be forcibly terminated.
- Stage status is populated for every canonical stage.

## Validation snapshot

- `python -m compileall src scripts tests`: passed.
- Full pytest on clean committed HEAD: 890 passed, 0 failed, 8 skipped in 83.37 seconds.
- Focused safety matrix: 31 passed, 0 failed.
- Pipeline/integration/Agent Brain matrix: 67 passed, 0 failed.
- Deterministic and `llm_mock` canonical scenarios: passed.
- SAFE-Router evaluation: 300 cases, true stage re-execution, zero LLM calls.
- Agent Brain comparison: 300 cases; deterministic fact preservation, safety
  revalidation, and mandatory/blocked/confirmation retention all `1.0` in both
  primary arms; no boundary or execution violations.
- FireAgent-Bench smoke: 3 cases, score 0.3217, passed.
- Clean freeze preflight on exact HEAD: passed with
  `behind_main=0` and `formal_freeze_allowed=true`.
