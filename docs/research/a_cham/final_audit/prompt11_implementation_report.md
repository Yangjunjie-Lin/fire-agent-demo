# Prompt 11 Implementation Report

## Environment and decision

- Repository: `Yangjunjie-Lin/fire-agent-demo`
- Root: `D:/UoM_CS/Research Evidence Portfolio/CUHK-Shenzhen RA/fire-agent-demo`
- Branch/commit: `feat/research-grade-evaluation-hardening` / `9d7eeb7`
- Initial workspace: clean; modified 0, untracked 0
- Python/OS/DB: Python 3.12.6; Windows 11 build 26200; SQLite 3.45.3
- Versions: ACTAH-v1; compiler 1.0.0; invalidation 1.0.0; selector
  1.0.1; MARP exact/scalable 1.0.0; reverification executor/reuse/oracle
  1.0.0; DAP-Bench v1; evaluator 1.0.0
- Final decision: **CONDITIONAL PASS**

## Prompt 1-10 verification

| Prompt | Claimed | Verified | Evidence / remaining defect |
| --- | --- | --- | --- |
| 1 scope/architecture | baseline pass/partial A-CHAM | VERIFIED | canonical architecture and boundary scans; freeze docs |
| 2 contracts/DB | PASS | VERIFIED | migrations 001-007 and persistence suite |
| 3 ESCP adapter | PASS | VERIFIED | normalization, dependencies, initial certificate transaction tests |
| 4 ACTAH | implemented | VERIFIED | 12/9/5/4 closed model, validator/fingerprint/persistence tests |
| 5 dependency | PASS | VERIFIED WITH QUALIFICATION | formal/curated 1.0; structured completeness assumption |
| 6 invalidation | PASS | VERIFIED WITH QUALIFICATION | all safety gates pass; bounded event vocabulary |
| 7 mode | PASS | VERIFIED WITH QUALIFICATION | formal/curated Macro-F1 1.0; finite visible gold |
| 8 MARP | bounded PASS | VERIFIED WITH QUALIFICATION | 24/24, unsafe 0, exact gap 0; small visible set |
| 9 reverification | CONDITIONAL PASS | VERIFIED SAFETY / PARTIAL EFFICIENCY | equivalence gates pass; latency/reuse targets fail |
| 10 DAP-Bench | CONDITIONAL PASS | VERIFIED INTEGRITY / PARTIAL VALIDITY | 2400 records, leakage/oracle 0; expert 0/120, scope target fails |

## Evaluation planes and ablations

Stage-Level Component Assurance uses assurance fixtures/formal oracles;
Internal End-to-End uses DAP raw predictions/evaluator; External DeepEval is
`OFFLINE_CONTRACT_ONLY_NO_REAL_DEEPEVAL_JUDGE`. Code paths, data paths, gold,
metrics, outputs, authority, and stores are isolated; no external judge changed
a runtime verdict.

| Ablation | Result (primary, safety, efficiency delta) | Significance |
| --- | --- | --- |
| A1 Temporal | -0.2745, 0, +0.0885 | descriptive only |
| A2 Hypergraph | -0.6527, +0.1542, +0.4385 | descriptive only |
| A3 Authority | -0.4180, +0.0500, +0.3198 | descriptive only |
| A4 HITL | -0.2569, 0, +0.0458 | descriptive only |
| A5 Rule | 0, 0, +0.1906 | descriptive only |
| A6 Evidence | -0.6851, +0.2083, +0.2500 | descriptive only |
| A7 State | -0.5815, +0.1208, +0.2833 | descriptive only |
| A8 Cut | -0.1481, 0, -0.0094 | descriptive only |
| A9 Dominator | -0.1481, 0, -0.0094 | descriptive only |
| A10 MARP cost | -0.1481, 0, -0.0094 | descriptive only |
| A11 Full vs selective | 0, 0, -0.1750 | descriptive only |
| A12 Cache | 0, 0, 0 | descriptive only |
| A13 Periodic reconciliation | N/A, not in frozen method | N/A |
| A14 Optional LLM proposal | N/A, disabled by default | N/A |

## Primary and efficiency gates

Formal A-CHAM: dependency precision/recall/critical/hard recall 1.0; invalidation
critical/hard recall and impact precision/recall 1.0; mode Macro-F1 1.0;
hard-obligation coverage and incremental/full agreement 1.0. Unsafe release,
unsafe preservation, stale survival/persistence, unsafe NO_OP/local/repair/
incremental/cache acceptance, revoked reuse, blocked/forbidden violations,
missed blocks, catastrophic mode errors, and critical mismatch are all 0.

Efficiency: scalable median optimality gap 0 <=5% and Prompt 8 preserved-step
ratio 0.5417. DAP scope/proof reuse is 0.178-0.184 <0.40. Prompt 9 five-replay
latency reduction is -727.97 rather than >=0.25. The safety contribution holds;
the efficiency superiority claim does not.

## Minimal fixes made

| Path group | Change | Reason | Runtime / benchmark semantics |
| --- | --- | --- | --- |
| `shared/llm/{client,factory}.py` | default runtime caller enforcement for sync/async/mock clients | close direct transport caller gap | runtime safety tightened; no model/result change |
| Agent Brain generic client test | forbidden caller and accepted Agent Brain regression | verify boundary | test only |
| DAP leakage/release scripts | add repository-root bootstrap | direct clean-root invocation failed | no gold/generator/threshold change |
| maintenance docs script | add repository-root bootstrap | direct invocation failed | no runtime change |
| final audit documents | add evidence/claim/readiness records | Prompt 11 deliverables | documentation only |
| fresh DAP run artifacts/checksum manifest | retain command evidence | recursive cleanup was safety-policy blocked | no benchmark version/gold change |

## Test record

| Command | Result | Duration |
| --- | --- | ---: |
| full `pytest -q` | 2022 passed, 8 skipped, 0 failed, 6 warnings | 589.03 s |
| architecture/assurance/DAP/security subset | 487 passed | 172.33 s |
| migration/persistence subset | 45 passed | 14.33 s |
| LLM boundary touched set | 37 passed | 25.42 s |
| leakage audit | 2400 valid; hidden/exact/gold/path leakage 0 | 13.1 s |
| formal DAP run | four x 1200 predictions, no run errors/timeouts | 44.2 s |
| formal A-CHAM evaluator | 1200 scored, all safety gates pass | 5.2 s |
| Ruff / compileall / architecture / evaluation / docs | exit 0 | recorded in reproducibility audit |

Eight skips were reported, not hidden: one stale commit-bound registry, one
missing optional fixture, and six unsupported Windows symlink cases.

## Internal score and paper structure

Internal score: **87/100** (Architecture 10, Contracts 8, ACTAH 8, Dependency 9,
Invalidation 10, Mode 8, MARP 8, Reverification 7, Formal 7, Benchmark 6,
Baselines/Statistics 2, Artifact 4). This score does not replace gates.

Frozen paper outline: Introduction; Problem Formulation; System Boundary and
Threat Model; ACTAH; A-CHAM (Dependency, Invalidation, Mode, MARP, Selective
Re-verification); Formal Properties; DAP-Bench; Experimental Setup; Results
RQ1-RQ4; Related Work; Limitations; Conclusion. No new method section is added.

