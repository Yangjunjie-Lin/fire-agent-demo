# Research Claims And Evidence

This map separates evidence-backed claims from claims that remain unproven. It uses existing offline artifacts only and does not alter gold labels.

## Evidence Artifacts

- `tests/evaluation/fireagent_bench/results/seed_curated/full_system_mock.json`
- `tests/evaluation/fireagent_bench/results/seed_curated/full_system_mock_predictions.json`
- `tests/evaluation/fireagent_bench/results/seed_curated/ablation_table.json`
- `tests/evaluation/fireagent_bench/results/seed_curated/causal_ablation_table.json`
- `tests/evaluation/fireagent_bench/cases/fireagent_bench_seed_curated.jsonl`

## Claims

- Proven: FireAgent-Bench can produce offline seed_curated metric summaries and module reports from existing artifacts.
- Proven: Existing reports distinguish `diagnostic_trace_intervention` from `causal_reexecution`.
- Proven: Re-executed causal ablation artifacts exist for rule evidence, knowledge evidence, dynamic state, risk assessment, agent brain, safety checker, and HITL when the seed result files are present.
- Partially proven: Module contribution can be measured only for modules with valid causal re-execution artifacts and verified disabled-module call counts.
- Unproven: Semantic adapter, whole SAFE-Router, and composer final gate causal contributions, because clean disable switches/re-execution artifacts are not currently registered.
- Unproven: Real-world emergency effectiveness or deployment safety; the benchmark is offline.
- Unproven: Expert-level annotation validity; seed_curated labels are manually curated but not independently expert-adjudicated.
- Unproven: Full GraphRAG effectiveness; the knowledge layer is lightweight hybrid lexical/vector/graph retrieval, GraphRAG-style, not full GraphRAG.

## Module Contribution Status

- `agent_brain`: status=`measured_contribution`, causal_reexecution_valid=True, primary_delta=0.4779
- `composer_final_gate`: status=`not_causal_reexecution`, causal_reexecution_valid=False, primary_delta=0.0000
- `dynamic_state_layer`: status=`measured_contribution`, causal_reexecution_valid=True, primary_delta=0.0032
- `end_to_end`: status=`not_causal_reexecution`, causal_reexecution_valid=False, primary_delta=0.0000
- `hitl`: status=`measured_contribution`, causal_reexecution_valid=True, primary_delta=0.0713
- `knowledge_evidence_layer`: status=`measured_contribution`, causal_reexecution_valid=True, primary_delta=0.0207
- `risk_assessment`: status=`limited_measured_contribution`, causal_reexecution_valid=True, primary_delta=0.0000
- `rule_evidence_layer`: status=`limited_measured_contribution`, causal_reexecution_valid=True, primary_delta=0.0000
- `safe_router`: status=`not_causal_reexecution`, causal_reexecution_valid=False, primary_delta=0.0000
- `safety_checker`: status=`measured_contribution`, causal_reexecution_valid=True, primary_delta=0.0693
- `semantic_adapter`: status=`not_causal_reexecution`, causal_reexecution_valid=False, primary_delta=0.0000

## Ablation Protocol Guardrails

- `diagnostic_trace_intervention` can identify sensitivity in completed traces but cannot establish causal contribution.
- `causal_reexecution` must independently re-run the pipeline with the module disabled.
- A causal ablation must prove the disabled module's `call_count=0`; otherwise its contribution claim remains unproven.
- Near-zero deltas must be reported as limited measured contribution, not hidden or inflated.
