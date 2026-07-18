# Composer + Final Gate M3

M3 是确定性的安全约束展示与发布层。它只投影 Safety Checker M2 与 HITL 的
canonical 权威字段，将其转换为语言无关 ContentUnit，执行封闭的可见性策略，
构造确定性 RenderPlan，验证结构化内容与文本严格等价，并选择性发布用户安全响应。

权威链保持不变：

`Agent Brain → ESCP → Safety Checker → HITL → Deterministic Composer → Final Gate`

Composer 只有 presentation-only 权威，不能调用 LLM、创建或批准行动、修改风险、
恢复 blocked/revision 行动或授权执行。Final Gate 只有输出可见性和发布权威，只能
缩小、不能扩大任何上游权威集合。

M3 canonical artifacts 包括 `ContentUnit`、`StructuredBriefingV2`、`RenderPlan`、
`FinalGateDecisionV3`、`UserVisibleResponse` 和
`FinalReleaseAssuranceCertificate`。`approved_candidate_actions`、`display_text`、
`final_response`、`final_response_allowed` 仅为兼容视图，不是权威来源。

blocked action notice 是通用政策禁止提示，不泄露被阻断的操作性指令。条件行动必须
具有绑定当前 Safety 结果的 HITL release receipt。中英文共用同一组 ContentUnit、
行动、citation、omission 与 release status。

证书是确定性审计完整性证书，不是密码学签名、formal proof、生产认证或现实可执行
证据。development benchmark 仅由 deterministic policy fixtures 与 synthetic
adversarial cases 构成，不是消防专家 Gold，也不是人因可用性研究。系统始终禁止
现实世界自动执行。
