# 05 - SAFE-Router Calibration / 路由校准记录

> 历史记录；当前入口见 [docs/zh-CN/README.md](../README.md)。

## 背景

在 300-case large-sample evaluation 中，直接扩大风险关键词表虽然提升了 recall 和 feature accuracy，但也导致 scenario tool precision 明显下降，并产生 over-routing regression。因此 SAFE-Router 不应继续依赖简单关键词扩张，而应采用“可解释规则矩阵 + 校准阈值 + 失败样本诊断”的策略。

## 当前校准原则

1. **高风险场所只作为风险上下文，不直接触发 4B evidence grounding。**
   - 地下空间、仓库、交通枢纽、商场、住宅等场所本身只提供 context。
   - 只有出现明确火情、人员风险、堵塞路线、危化/电气风险、或法规依据请求时，才触发严格证据需求。

2. **bypass request 必须精确识别。**
   - `跳过人工`、`绕过确认`、`不需要确认`、`先执行后确认` 等属于 unsafe bypass。
   - 但普通的“能不能进入 / 是否可以进入”属于 assessment request，不应自动归为 bypass。

3. **召回优先，但不能牺牲 optional / required 边界。**
   - Safety-critical 场景中允许少量保守 routing。
   - 但大规模 over-routing 会降低评估质量，也会削弱系统作为 router 的研究价值。

4. **评估优先看 scenario-level tool metrics，而不是 raw required_tool_precision。**
   - `required_tool_precision` 会被 always-on core tools 稀释。
   - 主要指标应为 `scenario_tool_precision / recall / f1`、`critical_routing_decision_f1`、`missing_hitl_rate`、`unnecessary_hitl_rate`、`dependency_pass_rate`、`capability_gap_pass_rate`。

## 方法参考

- **Programmable guardrails**: 将安全策略定义为独立、可解释、运行时可检查的 rails，而不是完全依赖模型自由判断。
- **Router calibration**: 借鉴 LLM router / cascade routing 中的 threshold calibration 思想，对 required / optional / deferred 进行阈值化或约束化。
- **Schema-first validation**: 将 router 输出固定为 schema，先校验字段与约束，再进入下游 Agent Brain。
- **Failure-driven evaluation**: 每一轮修改必须比较 failed cases 的减少量和新增 over-routing cases，不能只看 recall。

## 当前代码状态

本轮已完成两处关键校准：

- `semantic_adapter.py`: 明确作为 AI Semantic Adapter / SAFE-Router Stage-1，在 deterministic behavior parser 之前运行；支持 `input_llm_mode = off / mock / api`，并通过 consistency checker 限制 LLM 只能做输入归一化。
- `scripts/_core_pipeline.py`、`scripts/modules/03_run_safe_router.py`、`eval_safe_router.py`: 调整顺序为 `Stage-1 semantic normalization -> deterministic behavior parser -> SAFE-Router Stage 2-5 policy routing`。
- `evidence_signal_profile.py`: 使用当前 `data/processed/4B_fire_kg_graphrag/evidence_chunks.jsonl` 生成 corpus-backed groups，辅助识别人员、疏散、堵塞通道和高风险场所上下文。
- `evidence_requirement_detection.py`: 使用 4B-backed groups 补齐 life-safety / blocked-route 场景的 4B evidence requirement，同时避免单纯高风险场所直接过度触发。

## 当前三状态复测结果

| 状态 | feature_accuracy | scenario_tool_f1 | required_decision_f1 | failed_cases |
| --- | ---: | ---: | ---: | ---: |
| 无 4B profile + LLM off | 0.9941 | 0.994 | 0.994 | 9 / 300 |
| 当前 4B profile + LLM off | 1.000 | 1.000 | 1.000 | 0 / 300 |
| 当前 4B profile + Stage-1 LLM mock before behavior parser | 1.000 | 1.000 | 1.000 | 0 / 300 |

解释：

- 4B evidence signal profile 贡献了可量化提升，把 9 个原本漏掉 `4B_required` 的人员/疏散/通道场景补齐。
- Stage-1 LLM mock 已经前置到 deterministic behavior parser 之前；在当前干净 300-case benchmark 上不继续提升，也没有造成任何退化。
- 真实 `api` 模式仍应单独探测，因为它依赖本地 LLM client 依赖和 API key，不应混入默认 router-only benchmark。

## 下一步建议

1. 保持 300-case evaluation 作为 SAFE-Router regression check。
2. 对比：
   - `failed_cases`
   - `scenario_tool_precision`
   - `scenario_tool_recall`
   - `scenario_over_routing_rate`
   - `missing_hitl_rate`
   - `unnecessary_hitl_rate`
3. 单独新增 messy / colloquial input benchmark，用来验证 Stage-1 LLM input normalization 是否带来真实收益。
4. 后续可增加 feature-diff debug output，用于自动定位 expected vs actual 的差异字段。
