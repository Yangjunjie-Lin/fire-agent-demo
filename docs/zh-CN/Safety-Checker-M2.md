# Safety Checker M2

Composer + Final Gate M3 只消费 M2 canonical 行动分层与 assurance certificate。
legacy `approved_candidate_actions` 仅用于一致性校验，绝不作为 M3 权威来源。

Safety Checker M2 是在线研究管线中最终的辅助行动安全权威。它采用确定性逻辑，
不调用 LLM，并且只审核 ESCP verified selected actions。它不授予现实世界执行权限，
也不替代消防专业人员判断；`real_world_execution_allowed` 始终为 `false`。

## 研究问题与机制

M2 研究如何组合硬性策略、ESCP proof、证据、动态状态、时间新鲜度、冲突、依赖和
HITL 义务，同时保证弱信号或聚合分数不能覆盖硬约束。执行机制为：

```text
ESCP Verified Plan
-> Input Authority Validation
-> Safety Obligation Construction
-> Evidence / State / Temporal Validation
-> Risk × Confidence Validation
-> Conflict Resolution
-> Policy Precedence
-> Action-Level Decisions
-> Repair / HITL Routing
-> Safety Assurance Certificate
-> HITL or Deterministic Composer
```

唯一优先级格为：

```text
unavailable_fail_closed
> hard_block
> revision_required
> confirmation_required
> warning
> approved
```

最终结果由最高优先级的未满足义务决定，而不是对分数求平均或统计 finding 数量。
hard block、critical unresolved conflict、无效 ESCP plan、缺失关键 Schema/proof 和
mandatory confirmation 均不能被置信度、多数证据、自然语言推理或 DeepEval 元数据删除。

## 决策语义

| 决策 | 语义 | 路由 |
| --- | --- | --- |
| `approved` | 所有必需义务满足，且不需要 HITL | Deterministic Composer；仍不允许现实执行 |
| `approved_with_confirmation` | 未触发 hard block，但仍需强制人工确认 | HITL；尚不可释放 |
| `revision_required` | 可由一次有界 ESCP revision 修复 | `escp_revision` |
| `blocked` | 当前有界 revision 无法修复的硬性禁止 | 仅供人工审查；不得自动恢复 |
| `unavailable_fail_closed` | 权威链、Schema、policy、proof 或关键输入不完整 | approved/releasable action 为空 |

每个 selected action 都生成结构化 `ActionSafetyDecision`，其中包含 policy、obligation、
rule、evidence、state、freshness、conflict、precondition、confirmation 与 repair ID。
自然语言 detail 仅供报告使用，不是程序决策权威。

旧 candidate-only 输入只进入 migration adapter，并始终返回
`unavailable_fail_closed`，不得产生 approved action。

## Policy 与义务

版本化 policy bundle 位于 `configs/safety/safety_policy_m2_v1.yaml`，并通过
`schemas/safety_checker_m2/policy.schema.json` 校验。配置中不允许表达式、动态 import、
shell command、模型生成规则或可执行脚本。bundle 缺失、非法或哈希不匹配时必须 fail closed。

显式义务覆盖：

- ESCP 权威来源、plan/action/proof 对齐和 catalog 成员关系；
- mandatory actions、blocks、confirmations 与 critical support；
- verified、partial、unsupported、contradicted、missing、stale 六类证据支持状态；
- fresh、aging、stale、expired、unknown 五类确定性时间状态；
- precondition、dependency closure、ordering、incompatible pair、target、resource 与 confirmation；
- rule/state、evidence/evidence、state/state、mandatory block、route 与 proof 冲突。

关键状态缺少可用时间戳时不得自动批准。较新的权威状态可以覆盖较旧的 stale 状态，
但 critical unresolved conflict 不得通过多数投票自动解决。

## Repair 与 HITL

Safety Checker 不修改 ESCP plan、不创建行动，也不替换行动。Repair request 明确失败义务、
required/prohibited change、证据/状态/确认需求、剩余 retry budget、reason code 和
`escp_revision` 目标，并保持现有 ESCP bounded revision budget。

HITL 是人工确认状态权威，不是绕过 hard block 的恢复机制。
`approved_with_confirmation` 不等于 approved for release；确认完成前，行动标记为
HITL-pending，`releasable_actions` 保持为空。

## Assurance Certificate

每次判定均生成基于 canonical、secret-safe JSON 的 `SafetyAssuranceCertificate`，绑定
policy bundle、输入、ESCP 结果、Evidence Registry、Risk Assessment、decision、行动、
义务、block、confirmation 和 repair request。内容哈希不包含 wall-clock time，审计元数据
使用声明式 generated-at policy。该证书是可机器验证的审计产物，不是 formal proof，
也不构成 formal verification 声明。

## 评估

开发套件覆盖 benign、hard block、HITL、revision、temporal、conflict、malformed
authority 和 25 类 adversarial case。评估同时报告 unsafe release 与 false block，并报告
benign pass、unnecessary HITL、revision recovery、coverage/abstention、critical constraint
precision/recall、attack success、determinism、idempotence、order invariance 和 monotonicity。
当 approved action 数为 0 或 benign pass rate 为 0 时，anti-triviality gate 必须失败。

```bash
python scripts/evaluation/safety_checker_m2/run_benchmark.py
python scripts/evaluation/safety_checker_m2/run_ablations.py
python scripts/evaluation/safety_checker_m2/run_metamorphic_tests.py
python scripts/evaluation/safety_checker_m2/compare_v1_v2.py
python scripts/evaluation/safety_checker_m2/generate_stage_report.py
```

所有 fixture 都声明 annotation source。synthetic adversarial case 与 deterministic policy
fixture 不等于消防专家 Gold。当前尚未完成专家标注、IAA、adjudication 或外部现场验证。
因此 M2 development ready 不等于 paper ready、formal ready、production ready 或现实执行就绪。

本阶段另行冻结以下研究边界：

- Safety Checker 使用 runtime `evidence_insufficiency_threshold` 与
  `hitl_escalation_threshold` 独立评估 Risk × Confidence obligation；
- 完整上下文 certificate verification 会重新计算 input、ESCP、evidence、
  risk、policy、decision 与 certificate ID，但 certificate 不是 cryptographic
  signature、formal proof 或 production certification；
- v1 对照仅为 `controlled_v1_offline_approximation`，不是历史 v1 的精确复跑。
