# A-CHAM CCCS v1 Batch 2 Implementation Report

## Starting revision and worktree

- Branch: `develop`
- Exact starting commit: `26bd7c348ef5a7051b2c431405f41a0e3de55074`
- Starting log: `26bd7c3 Clarify legacy baseline status and research package ownership`
- Starting worktree: clean (`git status --short` produced no paths).
- `git fetch origin develop`: exit 0.
- `git rev-list --left-right --count origin/main...HEAD`: `0 39`.
- `git diff --check`: exit 0 before implementation.

No commit, push, merge, branch creation, or pull request was performed.

## Modified and added files

Modified tracked files:

```text
.github/workflows/a-cham-cccs-reference.yml
benchmarks/a_cham_cccs_v1/dataset.py
benchmarks/a_cham_cccs_v1/methods.py
benchmarks/a_cham_cccs_v1/runners/run.py
configs/research/a_cham_cccs_v1/claim_matrix.yaml
src/fire_agent_demo/research/a_cham_cccs/context/__init__.py
src/fire_agent_demo/research/a_cham_cccs/context/realisability.py
src/fire_agent_demo/research/a_cham_cccs/oracle/differential.py
src/fire_agent_demo/research/a_cham_cccs/oracle/exhaustive.py
src/fire_agent_demo/research/a_cham_cccs/research_contract.py
```

Added files:

```text
artifacts/a_cham_cccs_v1/batch_2_implementation_report.md
benchmarks/a_cham_cccs_v1/behavioural.py
benchmarks/a_cham_cccs_v1/generators/__init__.py
benchmarks/a_cham_cccs_v1/generators/semantic_small.py
benchmarks/a_cham_cccs_v1/generators/semantic_small_manifest.yaml
configs/research/a_cham_cccs_v1/theorem_evidence_registry.yaml
schemas/research/a_cham_cccs_v1/theorem_evidence_registry.schema.json
scripts/research/a_cham_cccs/validate_theorem_evidence.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/__init__.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/abstraction.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/cart.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/coalgebra.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/context_generator.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/contracts.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/differential.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/distinguishing.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/gcsi.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/markov.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/public_semantics.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/rfec.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/testing.py
src/fire_agent_demo/research/a_cham_cccs/behavioural/totalisation.py
src/fire_agent_demo/research/a_cham_cccs/oracle/contextual.py
src/fire_agent_demo/research/a_cham_cccs/oracle/observation_projection.py
src/fire_agent_demo/research/a_cham_cccs/oracle/reference_projection.py
tests/research/a_cham_cccs/batch2_helpers.py
tests/research/a_cham_cccs/test_behavioural_benchmark.py
tests/research/a_cham_cccs/test_behavioural_counterexamples.py
tests/research/a_cham_cccs/test_bounded_source_context_generation.py
tests/research/a_cham_cccs/test_cart_assumption_variance.py
tests/research/a_cham_cccs/test_cart_fixed_point.py
tests/research/a_cham_cccs/test_cart_quiescence.py
tests/research/a_cham_cccs/test_cart_uncontrollable_outcomes.py
tests/research/a_cham_cccs/test_cart_vs_context_testing.py
tests/research/a_cham_cccs/test_distinguishing_witness_realisability.py
tests/research/a_cham_cccs/test_fibred_markov_condition.py
tests/research/a_cham_cccs/test_gcsi_independent_construction.py
tests/research/a_cham_cccs/test_oracle_independence.py
tests/research/a_cham_cccs/test_owner_indexed_coalgebra.py
tests/research/a_cham_cccs/test_rfec_construction.py
tests/research/a_cham_cccs/test_state_indexed_strategy_realisability.py
tests/research/a_cham_cccs/test_theorem_evidence_registry.py
```

## Batch 1 audit and repairs

The starting Batch 1 commands were rerun rather than accepted from the previous
report: editable installation, frozen-contract validation, the CCCS suite, and
the Gold-blind `correctness_small` oracle/reference run all succeeded.  The
audit found and repaired these issues:

- `A-CHAM-CCCS-Reference` now reports `REFERENCE_SEMANTIC_CORE`, not a formal
  algorithm reproduction; its scope is the bounded Batch 1 open-product core.
- The immutable research contract remains frozen.  The mutable theorem evidence
  registry and a separate schema/validator now carry evidence status.
- The concrete oracle no longer imports or calls the reference certificate
  feature extractor.  It returns concrete configurations and transitions;
  `oracle/observation_projection.py` independently projects concrete public
  behaviour.  Reference projection still starts from feature/open-product
  states.
- Arena strategy choices now use `StrategyChoiceKey(context_id,
  source_control_state, source_resource_signature, edge_key, transition_id)`.
  Policy choices are deterministic per source state and non-policy choices
  cannot be deleted.
- `semantic_small` deterministically generates 100 finite instances from fixed
  seed `20260725`; its manifest records contexts, state/resource bounds,
  ownership, branching, quiescence and generation coverage.  The suite has 720
  reachable states and 690 concrete transitions, with zero Batch 1 mismatches.

## Batch 2 implementation

The added behavioural surface is:

```text
concrete source configurations -> independent public source oracle
open product -> RFEC -> declared GCSI -> owner-indexed CART
```

`BuildRFEC` retains every reachable `OpenProductState`, stable `EdgeKey`,
owner-indexed step, public menu, public observation, terminal state and explicit
quiescence.  Equal labels with unequal owner/phase/schema/outcome/effect/target
remain distinct edges.

`alpha_GCSI` reads only the frozen `GCSIAbstractionSpec`: public feature,
port/resource, phase/context, commitment, menu and observation fields.  It does
not import CART, testing, witnesses, histories, or a global state ID.  `BuildGCSI`
stores non-empty fibres.  `CheckFibredMarkovCondition` reports rather than
refines a structured counterexample with both representatives, enabledness,
observations and target classes.

`CARTPreorder`/`CARTEquivalence` calculate a finite greatest fixed point.  They
retain owner variance: exact policy guarantees and system responses,
contravariant environment assumptions, universal uncontrollable outcome
matching, and explicit terminal/quiescence checks.  Every removal records a
reason and a finite `DistinguishingWitness`.  Input totalisation explicitly
labels `DISABLED`, `ASSUMPTION_VIOLATION`, `INVALID_OUTCOME`,
`INVALID_POLICY_MOVE`, and `QUIESCENT` with an owner.

Source test contexts are generated as well-typed `L_Ctx^FRPC` programs before
GCSI or CART runs.  Bounds cover control/memory/resource/branch/trace limits,
ports and owner sequences.  The testing oracle directly executes source
transitions and concrete certificates; it is not an arena-strategy enumerator.
`CheckCARTContextAgreement` compares all bounded RFEC pairs and retains any
mismatch with state pair, context, trace, owner sequence, resource visibility
and first divergent observation.  A witness is only marked
`SOURCE_REALISED_WITNESS` after the source type checker and concrete source
interpreter replay the divergent source context; otherwise it remains
`ARENA_ONLY_WITNESS`.

## Differential results

- Generated semantic instances: 100, fixed seed, no retry-on-failure path.
- Batch 1 source/public oracle versus feature/open-product reference: 720
  reachable states, 690 transitions, zero mismatch.
- `behavioural_adversarial`: 40 generated adversarial instances, zero CART /
  source-context mismatch after correcting the public-observation matching rule.
- `behavioural_small`: 50 generated finite instances, zero unexplained CART /
  source-context mismatch.
- `behavioural_small` compared 2,880 RFEC state pairs.  CART and bounded source
  testing each classified 360 of those pairs as equivalent; mismatch count was
  zero.
- Accepted default GCSI fibres: zero fibred Markov violations.
- No arena-only witness is reported as source realised.

The retained development counterexample was a legitimate observation-semantics
failure: CART compared only release/audit fields and merged states that differed
in public certificate and context observation.  The repair made the full
declared public observation part of CART matching; no context primitive was
added.

## Evidence and runtime boundaries

The theorem evidence registry upgrades only these bounded targets:

- `CERTIFICATE_FEATURE_ADEQUACY`
- `STRATEGY_UNION_REACHABILITY_COLLAPSE`
- `SOURCE_ARENA_BIDIRECTIONAL_REALISABILITY`
- `CONTEXTUAL_BEHAVIOURAL_EXACTNESS`

`CONTEXT_PRESERVING_TRANSITION_EXACTNESS`,
`DSL_RELATIVE_UNIVERSAL_RELEASE_EXACTNESS`,
`CONTEXT_FIBRED_CROSS_LAYER_COHERENCE`, and
`PROPER_CUT_SYMBOLIC_SEPARATION` remain `NOT_IMPLEMENTED`.

The new package is offline research semantics only.  Static import checks and
the existing runtime non-interference checks reject online runtime, HTTP,
OpenAI, persistence and evaluator/Gold leakage.  CI fixes empty API keys and
disables network, real-world execution and persistence on Linux and Windows.
No DeepEval judge is called.

## Verification record

Commands run during this batch, all with exit 0 unless noted above:

```text
python -m pip install -e ".[dev,a_cham_research]"
python scripts/research/a_cham_cccs/validate_contract.py
python scripts/research/a_cham_cccs/validate_theorem_evidence.py
ruff check src/fire_agent_demo/research/a_cham_cccs benchmarks/a_cham_cccs_v1 scripts/research/a_cham_cccs tests/research/a_cham_cccs
python -m compileall -q src/fire_agent_demo/research/a_cham_cccs benchmarks/a_cham_cccs_v1 scripts/research/a_cham_cccs tests/research/a_cham_cccs
pytest -q tests/research/a_cham_cccs
python -m benchmarks.a_cham_cccs_v1.runners.run --config correctness_small --method A-CHAM-CCCS-Oracle --method A-CHAM-CCCS-Reference
python -m benchmarks.a_cham_cccs_v1.runners.run --config behavioural_small --method A-CHAM-CCCS-CART --method A-CHAM-CCCS-Context-Testing-Oracle
pytest -q tests/assurance tests/dap_bench
pytest -q tests/architecture tests/shared tests/stages
pytest -q tests/component_assurance tests/integration tests/security tests/robustness
pytest -q tests/submission_readiness tests/reproducibility
pytest -q
python scripts/submission/validate_repository_safety.py
python scripts/submission/validate_artifact_checksums.py
git diff --check
```

The dedicated CCCS suite result before the final acceptance rerun was `39
passed, 0 failed, 0 skipped`.  Deterministic benchmark hashes are reported by
the JSON runner and are reproducibility digests, not signatures.

Final test and validator counts:

```text
CCCS:                                      39 passed, 0 failed, 0 skipped
assurance + DAP-Bench:                    434 passed, 0 failed, 0 skipped
architecture + shared + stages:          497 passed, 0 failed, 1 skipped
component/integration/security/robust:    229 passed, 0 failed, 0 skipped
submission-readiness + reproducibility:    57 passed, 0 failed, 0 skipped
full repository:                         2248 passed, 0 failed, 9 skipped
repository safety:                       PASS (0 findings)
artifact checksums:                      PASS (0 mismatches)
```

The nine full-suite skips are the pre-existing stale formal-freeze registry
check, one absent formal-validator fixture, and unavailable Windows symlink
operations.  No CCCS correctness test was skipped.  The full suite completed in
787.09 seconds; the affected CCCS suite was rerun after the final Gold-isolation
repair and remained 39/0/0.

Two independent processes produced the same complete `behavioural_small` JSON
digest:

```text
85d4271eab40cff4c8388d11b0bc24105405b25d636e69211938508e11da5615
```

The benchmark/evaluator boundary constructs source-context Gold only in the
runner.  `cart_prediction` returns only its own RFEC/GCSI/CART relation and does
not call the source-context oracle, evaluator, or any Gold builder.

## Scope boundary

No full-abstraction theorem is proved.
All behavioural claims are bounded finite evidence unless accompanied by proof.
Factorisation, release, PCSI, Proper-Cut and paper readiness remain unimplemented.

Joint factorisation, two-slice transition factors, constructor DSL,
DSL-relative/universal release, cross-layer coherence, PCSI, Proper-Cut
experiments, paper figures and FireAgent runtime integration were not started.
Batch 3 may begin only after this bounded evidence remains green and a separate
joint registered factorisation design is approved.
