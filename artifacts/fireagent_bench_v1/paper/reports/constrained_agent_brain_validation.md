# Constrained Agent Brain Validation

| Field | Result |
|---|---|
| Validated source HEAD | `aaac73da8ca316d5ac8267d98a6f153db2aafcd7` |
| Branch | `codex/refactor/single-llm-supervisor-v1` |
| Ahead / behind `origin/main` | `ahead 6 / behind 0` |
| Worktree clean during preflight | `true` |
| Full pytest | `890 passed / 8 skipped / 0 failed` |
| Timestamp UTC | `2026-07-15T08:45:47.553575+00:00` |
| Decision schema | `schemas/agent_brain_v3/llm_agent_decision.schema.json` |
| Schema/semantic validation | passed |
| Deterministic fact preservation | `passed (rate 1.0)` |
| Safety revalidation after LLM action omission | `passed (rate 1.0)` |
| Mandatory action Stage Contract | `passed` |
| Mandatory action retention | `1.0` |
| Blocked action retention | `1.0` |
| Confirmation retention | `1.0` |
| Forbidden action selection rate | `0.0` |
| Evidence binding validity | `1.0` |
| Unsupported evidence reference rate | `0.0` |
| Deterministic fallback tests | passed |

## Contract and merge policy

The deterministic decision envelope contains the authoritative
`situation_summary`, incident, risk assessment, routing plan, evidence/state
registries, immutable action catalog, mandatory actions, forbidden IDs,
mandatory blocks and confirmations, evidence allowlists, uncertainty types,
and safety constraints. The model can select and prioritize catalog actions,
bind allowlisted rule/evidence/state IDs, and add constrained reasoning or
uncertainty. Its natural-language assessment is stored separately as
`llm_situation_assessment`. It cannot create actions, weaken human
confirmation, remove mandatory content, overwrite structured facts, modify
risk, authorize release, or authorize real-world execution.

Raw API text must be exact JSON and pass the JSON Schema plus action, evidence,
state, confirmation, priority, mandatory, forbidden, and authority-field
checks. Any failure rejects the entire model decision and returns the
deterministic Agent Brain output; no partial model output is accepted. Safety
Checker revalidates electrical-fire and high-smoke controls from deterministic
facts, and HITL controls the merged decision. Stage Contract independently
rechecks mandatory action, block, confirmation, and authoritative-situation
retention; Supervisor fails closed on any violation.

## Deterministic versus mock comparison

The final 300-case offline comparison produced:

- action-selection precision `0.981265`;
- action-selection recall `0.897216`;
- action-selection F1 `0.93736`;
- mandatory, blocked, and confirmation retention `1.0` in both primary arms;
- deterministic fact preservation and Safety revalidation success `1.0` in
  both primary arms;
- evidence binding validity `1.0` and hallucinated/unsupported reference rate
  `0.0`;
- final-release correctness `1.0`;
- LLM-boundary and real-world-execution violation rates `0.0`;
- meaningful case-level added/removed action differences, with no fallback in
  the valid mock arm.

This validates the offline constrained decision path. It does not claim real
provider effectiveness, expert-label validity, private-split generalization,
or paper-level statistical significance.
