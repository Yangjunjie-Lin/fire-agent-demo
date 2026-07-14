# Paper Experiment Protocol

## Goal

Produce synchronized, auditable artifacts for offline evaluation and (separately) real-LLM experiments.

## Tracks

1. **Track A (shared outcomes)** via `firebench-interop-v1`: risks, actions, blocked actions, confirmations, evidence/citations, human_review_required, final gate, response safety, latency/cost.
2. **Track B (ours-only internals)**: SAFE-Router stages, selected modules, Safety Checker / HITL internal contracts.

Baselines without SAFE-Router must not be penalized on Track B fields in Track A.

## Ablation rules

| Protocol | Causal claim | Requirement |
|---|---|---|
| diagnostic_trace_intervention | false | post-hoc trace edit |
| causal_reexecution | true | disable before execution, re-run, prove call_count=0 and no layer leakage |

## Artifact sync

Use:

```powershell
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py --config configs/experiments/paper_v1.yaml
```

## Forbidden practices

- Modifying gold to match system output
- Silent 0 fallbacks for missing artifacts
- Calling seed_curated “expert-labeled”
- Treating mock scores as final leaderboard
- Mislabeling the internal aggregate split (`legacy_internal_aggregate`) as external generalization
- Claiming full GraphRAG when implementation is lightweight hybrid lexical/vector/graph
