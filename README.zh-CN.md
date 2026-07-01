# 消防应急智能体 Demo

[English](README.md) | 中文说明

本项目是一个面向消防应急场景的 KG + GraphRAG + Agent + LLM-assisted Briefing 原型系统，当前已经完成从现场文本输入到安全辅助响应输出的 demo 级闭环，并加入端到端认证加密、hash-chain 审计日志、demo key 管理和可选的大语言模型辅助 briefing 生成。

> 本项目仅用于研究演示，不授权任何真实世界应急执行。

## 项目定位

当前仓库定位是 **消防应急 Agent 的数据底座与安全闭环 demo**。它不是生产级消防指挥系统，也不会自动下达真实现场处置命令。

## 当前进度

已完成模块包括：

```text
1. 现场输入 / 多源感知
2. 信息抽取与结构化
3. Query Router + Risk Assessor
4A. CAG / Prefix Cache 稳定规则
4B. Fire KG + GraphRAG-ready 证据数据
4C. Dynamic KG + Tools mock 数据
5. Agent Brain
6. Response Composer
7. Safety Checker
8. Human-in-the-loop
9. Final Response Composer
10. Crypto Auth v1.1
11. Audit Layer v1
12. Secure Full Pipeline Orchestrator
13. Key Management v1
14. LLM-assisted Briefing v1
```

## 核心能力

- 解析消防现场文本，抽取建筑、楼层、区域、火情、烟雾、人员和通道状态。
- 根据风险信号执行 Query Router 与 Risk Assessor。
- 匹配 4A 稳定规则、安全约束和 SOP 模板。
- 检索 4B evidence chunks，并使用候选 KG triples 做轻量 GraphRAG 扩展。
- 调用 4C mock tools 查询通道、传感器、装备和资源状态。
- 由 Agent Brain 生成候选行动、禁止行动和待人工确认项。
- 通过 Safety Checker 检查候选行动是否违反安全边界。
- 通过 Human-in-the-loop 控制最终响应是否允许生成。
- 通过 Final Response Composer 输出最终辅助响应。
- 可选调用 SiliconFlow / DeepSeek 兼容 Chat Completion API，根据安全门控后的 pipeline 结果生成自然语言 LLM-assisted Briefing。
- 当 LLM API key 缺失、模型不可用或请求超时时，系统自动回退到 deterministic final response，不影响主流程运行。
- 通过 Crypto Auth v1.1 对请求和响应进行签名、验签、加密和解密。
- 通过 Audit Layer v1 记录 hash-chain 审计日志。
- 通过 Key Management v1 使用 `.demo_keys/` 管理 demo key pair 和 public key registry。

## 一键展示

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

这是当前 research prototype 的推荐总入口。它会调用 demo control panel 输出安全的展示路线，不会默认调用 LLM、不会自动入库、不会修改 processed assets，也不会授权真实执行。

## LLM-assisted Briefing Demo

LLM-assisted Briefing 是一个可选增强层。它读取已经经过 Safety Checker 和 Human-in-the-loop 的 pipeline 结果，生成更自然、适合展示的中文 briefing。

LLM 不替代确定性安全链路，也不会覆盖：

- Safety Checker
- Human-in-the-loop
- `final_response_allowed`
- `real_world_execution_allowed`
- deterministic final response

如果 LLM API key 缺失、模型不可用或请求超时，系统会自动 fallback 到 `final_response_composer.display_text`。

运行 CLI demo：

```powershell
python scripts/demo/25_demo_llm_briefing.py
```

## Streamlit UI Demo

运行双语 Web UI：

```powershell
streamlit run app.py
```

UI 支持：

- 中文 / English 切换
- 现场场景输入
- 持久化 demo keys
- 模拟人工确认通过
- 选择拒绝的人工确认项
- 请求 / 响应加密认证状态
- 审计链验证状态
- 最终辅助响应预览
- 可选启用 LLM-assisted Briefing
- 单独的 LLM Briefing tab
- `.env` 本地配置 SiliconFlow / DeepSeek API
- LLM skipped / timeout / failed 时自动 fallback 到 deterministic final response

## 安全完整链路 Demo

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

期望输出中应包含：

```text
request_valid: True
response_valid: True
audit_valid: True
final_status: final_assistive_response_ready
real_world_execution_allowed: False
```

`real_world_execution_allowed: False` 表示该项目只生成辅助决策响应，不授权真实世界应急执行。

## 术语说明

- Safety Checker 的 `operator_gate` 表示安全检查与辅助决策门控，使用 `safety_checker_role`、`field_execution_readiness`、`execution_authority` 和 `safety_checker_authorizes_execution` 明确 Safety Checker 本身不授权执行。
- 真实执行是否允许，取决于后续落地时的授权人员、现场指挥体系、规程、训练和外部执行系统。
- `hazard_flags` 表示已知危险状态，`uncertainty_flags` 表示过期、未知或未确认状态。`all_risk_signals` 保留 `hazard_flags + uncertainty_flags`，用于兼容展示和旧 demo。
- `confidence_score` 不是单纯的传感器置信度，而是 decision readiness confidence，由 evidence support、dynamic state confidence、freshness 和 human confirmation readiness 共同决定。
- event `severity` 表示阈值事件触发严重性，不等同于最终 `risk_score`。
- scenario matrix 是 5 个 designed cases 的 sanity validation，不是正式 benchmark，不应表述为 100% accuracy。
- `unsafe_suggestion_rate` 当前是 heuristic unsafe suggestion rate。
- `blocked_action_correctness` 当前衡量 expected safety block 的 recall，不衡量 precision。

## Demo 模式

不模拟人工审批：

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py
```

期望输出：

```text
hitl_status: awaiting_human_confirmation
final_response_allowed: False
```

模拟人工确认通过：

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all
```

使用持久化 demo keys。如果 `.demo_keys/` 不存在，建议加上 `--init-demo-keys`：

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --use-demo-keys --init-demo-keys
```

模拟某个人工确认项被拒绝：

```powershell
python scripts/demo/23_demo_secure_full_pipeline.py --approve-all --reject CONFIRM_POWER_ISOLATION
```

期望输出：

```text
hitl_status: rejected_or_needs_revision
final_status: blocked_by_human_review
final_response_allowed: False
```

## 项目结构

```text
fire-agent-demo/
├── .env.example
├── README.md
├── README.zh-CN.md
├── SECURITY.md
├── CONTRIBUTING.md
├── CHANGELOG.md
├── ROADMAP.md
├── app.py
├── docs/
│   ├── README.md
│   ├── en/
│   ├── zh-CN/
│   └── assets/
├── data/
│   └── processed/
├── scripts/
│   ├── _compat.py                  # legacy wrapper helper
│   ├── showcase_prototype.py       # recommended top-level prototype showcase
│   ├── showcase_secure_pipeline.py # explicit top-level showcase
│   ├── demo/                       # recommended demo entrypoints
│   │   └── 39_demo_prototype_control_panel.py
│   ├── pipeline/                   # recommended pipeline entrypoints
│   └── *_demo_*.py                 # deprecated compatibility wrappers
├── src/
│   └── fire_agent_demo/
│       ├── agent/
│       ├── llm/
│       ├── input/
│       ├── knowledge/
│       ├── tools/
│       ├── security/
│       └── foundation/
└── tests/
```

## 文档导航

文档入口见 [docs/README.md](docs/README.md)。

常用中文文档：

- [项目概览](docs/zh-CN/00-项目概览.md)
- [系统架构](docs/zh-CN/01-系统架构.md)
- [数据底座](docs/zh-CN/02-数据底座.md)
- [Agent流程](docs/zh-CN/03-Agent流程.md)
- [安全链路](docs/zh-CN/04-安全链路.md)
- [Demo运行指南](docs/zh-CN/05-Demo运行指南.md)
- [开发指南](docs/zh-CN/06-开发指南.md)

## 安全边界

本项目不连接真实消防调度、传感器、BIM、GIS 或现场执行系统。最终处置必须由授权消防专业人员、现场指挥员或相关负责人确认。

`.env`、`.demo_keys/`、API key、私钥和 `data/processed/audit/*.jsonl` 运行时日志都不能提交到 Git。详见 [SECURITY.md](SECURITY.md)。

## 开发与测试

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

复制本地环境变量模板：

```powershell
copy .env.example .env
```

然后编辑 `.env`：

```env
SILICONFLOW_API_KEY=your_api_key_here
SILICONFLOW_BASE_URL=https://api.siliconflow.cn/v1
SILICONFLOW_MODEL=deepseek-ai/DeepSeek-R1-0528-Qwen3-8B

LLM_TEMPERATURE=0.2
LLM_MAX_TOKENS=1200
LLM_CONNECT_TIMEOUT_SECONDS=10
LLM_READ_TIMEOUT_SECONDS=120
LLM_WRITE_TIMEOUT_SECONDS=20
LLM_STREAM=0
LLM_ENABLE_THINKING=false
```

`.env` 只用于本地运行，不能提交到 Git。仓库中只保留 `.env.example`。

运行测试：

```powershell
python -m unittest discover -s tests -v
```

## 后续计划

后续计划见 [ROADMAP.md](ROADMAP.md)。
