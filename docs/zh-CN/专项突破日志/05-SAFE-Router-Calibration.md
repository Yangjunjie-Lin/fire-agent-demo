# 05 - SAFE-Router Calibration / 路由校准记录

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

本轮已退回上一次稳定口径，并保留最小安全增强：

- `input_normalization.py`: 保留窄范围 unsafe bypass signal。
- `scenario_classification.py`: 保留 bypass 场景分类，但不加入高风险场所自动升级。
- `risk_tagging.py`: 移除过宽 high-risk occupancy 和 direct-action 泛化，只保留窄范围 bypass patterns。
- `evidence_requirement_detection.py`: 移除 high-risk occupancy -> 4B 的直接触发，恢复 precision-calibrated evidence policy。
- `test_safe_router_contract.py`: 新增防过度路由回归测试，确保“地下商业街 + 记录通道状态”只触发 4C，不强制触发 4B。

## 下一步建议

1. 重新运行 300-case evaluation。
2. 对比：
   - `failed_cases`
   - `scenario_tool_precision`
   - `scenario_tool_recall`
   - `scenario_over_routing_rate`
   - `missing_hitl_rate`
   - `unnecessary_hitl_rate`
3. 若 failed cases 回到约 15 个或更低，再针对剩余 failed cases 做逐 case 修复。
4. 后续可增加 feature-diff debug output，用于自动定位 expected vs actual 的差异字段。
