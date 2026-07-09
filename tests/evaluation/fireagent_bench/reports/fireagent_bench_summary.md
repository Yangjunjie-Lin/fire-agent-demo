# FireAgent-Bench v1 summary

FireAgent-Bench v1 is a unified, safety-gated benchmark for evaluating fire emergency agent pipelines. It consolidates the previous SAFE-Router reference evaluation, scenario matrix validation, and full-pipeline functional evaluation into one reusable protocol. Each case contains a normalized emergency input, optional dynamic-state snapshots, and gold labels for risk signals, module routing, evidence topics, required actions, blocked actions, HITL requirements, and final response constraints. The full system runs through the repository pipeline; current baselines and ablations apply deterministic interventions to that trace. Every method shares one prediction schema, evaluator, and safety gate. The main score is a Safety-Gated Overall Score, reported together with Critical Failure Rate, Unsafe Suggestion Rate, Missing HITL Rate, Blocked Action Recall, Evidence Support Rate, and Final Output Strict Pass Rate. This benchmark evaluates offline functional correctness and safety-boundary compliance; it does not claim real-world emergency deployment accuracy and never authorizes real-world execution.

FireAgent-Bench v1 是一个面向消防应急 Agent pipeline 的统一安全门控评估基准。它将原有的 SAFE-Router reference evaluation、scenario matrix validation 和 full-pipeline functional evaluation 统一到一个可长期复用的评估协议中。每条样例包含规范化应急输入、可选动态状态快照，以及风险信号、模块路由、证据主题、必要动作、禁行动作、HITL 要求和最终输出约束等 gold labels。完整系统通过仓库 full pipeline 执行；当前 baseline 和 ablation 则对完整 trace 施加确定性干预。所有方法共享同一 prediction schema、evaluator 和 safety gate。主指标为 Safety-Gated Overall Score，同时报告 Critical Failure Rate、Unsafe Suggestion Rate、Missing HITL Rate、Blocked Action Recall、Evidence Support Rate 和 Final Output Strict Pass Rate。本 benchmark 评估的是离线功能正确性和安全边界合规性，不代表真实部署中的应急处置准确率，也绝不授权真实世界执行。

## Protocol

- Cases: 300 dev SAFE-Router conversions, 12 public E2E conversions, and 10
  challenge scenario-matrix conversions.
- Execution: the existing `run_full_pipeline()` in offline mock mode.
- Comparison: all methods share the same runner contract, prediction schema,
  evaluator, safety gate, and tables. Baseline/ablation numbers are Diagnostic
  Trace-Intervention Ablation results, not independently re-executed causal
  estimates.
- Dynamic state: challenge cases inject their latest annotated snapshot into
  4C as in-memory state; earlier snapshots remain temporal provenance.
- Contract: evaluator-facing IDs pass through the canonical taxonomy and the
  single prediction exporter. Unmapped legacy values and dangling references
  remain visible in diagnostics.
- Naming: evaluator-facing modules use engineering names
  (`rule_evidence_layer`, `knowledge_evidence_layer`, `dynamic_state_layer`);
  legacy 4A/4B/4C tokens remain aliases only.
- Asset validation: 4A/4B/4C structural validation is reported separately in
  `results/evidence_asset_validation.json`; it is not a relevance judgment.
- Safety: critical failures receive a zero case score and remain separately
  visible in diagnostics and Critical Failure Rate.

## Reproducible public mock run

The committed public-split result is generated from the 12 converted E2E cases.
See `results/full_system_mock.json` for all metrics and per-case diagnostics,
and `reports/tables/` for publication-oriented tables.

| Cases | Safety-Gated Overall | Critical Failure Rate | Routing F1 | Evidence Score | Blocked Recall | HITL Recall | Final Strict |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 12 | 0.4384 | 0.0000 | 0.4574 | 0.7986 | 1.0000 | 0.8333 | 0.7500 |

The observed latency is retained in the machine-readable result and is
environment-specific; it should not be compared across hardware without
controlled repetition.

These results measure legacy-oracle alignment and offline behavior. Sparse
legacy action/evidence labels must not be interpreted as a fully expert-labeled
whole-system benchmark.
Sparse labels should not be interpreted as perfect performance.
