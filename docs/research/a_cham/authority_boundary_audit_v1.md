# Authority Boundary Audit v1

Each finding below is tied to a file, function, field, schema, or test. A
passing static scan means the current repository path satisfies the tested
invariant; it is not a proof against every future caller.

## LLM transport and caller audit

| Finding | Evidence | Status |
| --- | --- | --- |
| Provider SDK imports are centralized | `runtime/contracts/architecture_boundary.py`: `ALLOWED_PROVIDER_IMPORT_PATHS` contains only `shared/llm/client.py` and evaluation-only `shared/llm/probe.py`; `tests/architecture/test_single_llm_boundary.py` runs the AST scan | `PASS` |
| Only Agent Brain is an online model-backed stage | `stage_registry.py`: `MODEL_BACKED_ONLINE_STAGES = {"agent_brain"}`; `llm_adapter.py:299-365` records mock/API calls with `caller="agent_brain"`; `stage_contracts.py` rejects non-allowed trace callers | `PASS` for canonical runtime path |
| Evaluation judge is separate | `control_planes/evaluation/external/deepeval_v1/providers/*` and `tests/architecture/test_authority_chain.py` mark judges external/non-authoritative; `check_evaluation_architecture.py` reports zero cross-plane findings | `PASS` |
| Composer, Safety, HITL, Router and Risk have no provider calls | AST scan and `rg` inventory found no provider import or model transport call in those runtime stage packages | `PASS` |
| Compatibility packages do not own online stage logic | `compatibility/output.py` forwards to canonical Final Gate or frozen v2; `agent/*` facades emit deprecation warnings; architecture tests reject legacy production imports | `PASS` for current imports |
| Direct shared transport caller enforcement | `shared/llm/client.py:256` and `:346` accept `caller` but do not call `assert_allowed_llm_caller`; `shared/llm/factory.py:17` publicly exposes `enforce_runtime_boundary=False` for probes/tests | `PARTIAL`; `BLOCKER_FOR_LATER_PROMPT` for hardening, no runtime edit in this audit |
| Network/API use in this audit | No paid model command was run; targeted tests use deterministic fixtures/stubs. `check_canonical_architecture.py` reports `paid_api_calls=0` | `PASS` |

## Action authority audit

| Path | Evidence | Status |
| --- | --- | --- |
| Catalog construction | `agent_brain/catalog.py:30-67` copies deterministic candidates and preserves `real_world_execution=False` | `PASS` |
| Model allowlist | `agent_brain/validator.py:71-136` rejects invented/forbidden IDs, missing mandatory actions, unknown support IDs, and weakened confirmation | `PASS` |
| ESCP planning | `escp/candidate_planner.py` builds plans from `action_catalog`; `escp/run_escp` filters outside/forbidden IDs and binds supports | `PASS` |
| ESCP verification | `escp/plan_verifier.py` checks catalog membership, mandatory/forbidden/blocked IDs, supports, stale/conflict/preconditions, confirmations, and returns `real_world_execution_allowed=false` | `PASS` for single plan |
| Bounded revision | `escp/bounded_revision.py` only reorders/removes noncritical work and explicitly forbids missing mandatory, forbidden, contradiction, stale, and conflict changes | `PASS` bounded scope; not A-CHAM repair |
| Safety authority input | `safety/checker/input_validator.py` and `stage_contracts.py` require ESCP selected/proof alignment and `action_authority_source=escp_verified_selected_actions` | `PASS` |
| Composer projection | `output/composer/briefing_builder.py` uses `project_authority`; `stage_contracts.py` checks composed IDs equal safety-approved IDs and blocks are preserved | `PASS` |
| Final release | `output/final_gate/service.py` derives visible actions only from approved/conditional projections and can only reduce visibility; `release_certificate.py` binds hashes | `PASS` |

## Approval and release paths

- Safety approval: `run_safety_checker` and `ActionSafetyDecision` in
  `runtime/stages/safety/checker/service.py`; it never approves outside ESCP
  verified selected actions. Statuses are deterministic and policy-precedence
  based.
- Human confirmation: `run_human_in_the_loop` and
  `build_hitl_release_receipt` in `runtime/stages/safety/hitl/*`; pending or
  rejected confirmations cannot become release eligible, and blocked actions
  cannot be restored.
- Release: `apply_final_gate` in `runtime/stages/output/final_gate/service.py`;
  it validates authority hashes, safety certificate context, citations,
  rendering integrity, language, sanitization, and visibility before building
  the release certificate.

Tests include `tests/stages/safety/checker/test_end_to_end_authority.py`,
`tests/stages/output/final_gate/test_authority_and_visibility.py`,
`tests/integration/pipeline/test_escp_safety_authority_chain.py`, and the
417-test architecture/boundary run recorded by this audit.

## Compatibility and bypass assessment

The frozen v2 compatibility Final Gate can be invoked through
`compatibility/output.py` for legacy payloads. It always returns
`real_world_execution_allowed=false`, but it is a separate legacy contract and
does not provide A-CHAM temporal identity. The shared LLM transport issue above
is the only identified boundary weakness that could let a future non-canonical
caller bypass the caller allowlist without changing the current orchestrator.

Overall authority result: `CONDITIONAL PASS`. Current canonical execution is
well constrained; direct transport hardening and cross-time authority records
remain prerequisites for later research prompts.
