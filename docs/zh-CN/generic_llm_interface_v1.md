# Generic LLM Interface v1

FireAgent 现在通过统一 chat model contract 使用
`openai_compatible` adapter。这里的含义是兼容 OpenAI Chat Completions
协议，并不表示只支持 OpenAI，也不表示已经支持所有 LLM 厂商。

三个概念严格分离：

```text
interface    = ChatModelClient / ChatModelResponse
adapter      = 通信协议；当前为 openai_compatible
provider_id  = 服务商或端点身份，例如 openai、siliconflow、
               openrouter、deepseek、custom
```

`ChatModelClient` 是完整接口：factory 返回的每个 adapter 都必须同时实现
同步 `chat()` 与异步 `achat()`，并返回同一稳定的 `ChatModelResponse`
结构。只实现其中一半的 adapter 不是有效 `ChatModelClient`。

任何兼容 Chat Completions 的服务都可只通过配置接入，Agent Brain 不按
provider 名称分支：

```dotenv
LLM_ADAPTER=openai_compatible
LLM_PROVIDER_ID=custom
LLM_API_KEY=...
LLM_BASE_URL=https://llm.example/v1
LLM_MODEL=provider/model-id
LLM_TEMPERATURE=0.2
LLM_MAX_TOKENS=1200
LLM_CONNECT_TIMEOUT_SECONDS=10
LLM_READ_TIMEOUT_SECONDS=120
LLM_WRITE_TIMEOUT_SECONDS=20
LLM_MAX_RETRIES=0
LLM_STREAM=0
```

`llm_api` 模式必须显式提供 `LLM_API_KEY` 和 `LLM_MODEL`。只有在明确使用
OpenAI SDK 默认端点时，`LLM_BASE_URL` 才可为空。缺失或非法配置会
fail closed 到确定性 Agent Brain；系统不会从模型名称猜测 provider。

`LLM_ENABLE_THINKING` 与 `LLM_THINKING_BUDGET` 只是一层迁移便利映射，
最终进入通用 `extra_body`，不会成为共享接口中的厂商专属字段。可复现性
元数据会递归清理 `extra_body`：保留 `enable_thinking`、
`thinking_budget`、`response_format`、`seed` 等安全推理参数，同时脱敏
凭证 key、Authorization 文本、URL query、secret wrapper 与任意对象表示。

Agent Brain 元数据记录 `llm_adapter`、`llm_provider`、`llm_model`、
`llm_configuration_source`、`llm_stream` 和 `llm_max_retries`，永不记录
API key 或 Authorization header。Agent Decision Schema、action catalog
约束、完整 deterministic fallback、Safety/HITL/Final Gate 权限与
`real_world_execution_allowed=false` 均保持不变。

## 凭证隔离

DeepEval External Judge 使用独立配置和凭证：

```dotenv
DEEPEVAL_JUDGE_ADAPTER=openai_compatible
DEEPEVAL_JUDGE_PROVIDER_ID=custom
DEEPEVAL_JUDGE_API_KEY=...
DEEPEVAL_JUDGE_BASE_URL=https://judge.example/v1
DEEPEVAL_JUDGE_MODEL=provider/judge-model
```

Judge 永不读取 `LLM_API_KEY`、`LLM_BASE_URL` 或 `LLM_MODEL`。它在
`DeepEvalBaseLLM` 包装层下复用共享 transport，并始终位于在线 pipeline
之外。构造过程保持 lazy：只有 `load_model()`、`generate()` 或
`a_generate()` 才会解析 Judge 凭证并创建共享 SDK transport。普通 CI
使用 `adapter: mock`，完全不发起网络请求。

重试权责按场景严格分离。Agent Brain 的 `LLM_MAX_RETRIES` 表示有界
SDK/transport 重试；DeepEval 的 `judge.max_retries` 表示 evaluator-level
metric retry budget，值为 2 时最多执行 3 次 evaluator attempt。DeepEval
创建的共享 transport 始终固定 `max_retries=0`，不存在乘法放大的 SDK
重试层。

DeepEval manifest 记录 `judge_adapter`、`judge_provider_id`、
`judge_model` 和 `judge_config_sha256`。v1 的 `judge_provider` manifest
字段仅是 `judge_provider_id` 的 deprecated compatibility alias；两者不一致
即非法，comparison 与 cache identity 均使用 `judge_provider_id`，该 alias
将在 schema v2 删除。脱敏配置最多记录 endpoint
环境变量标签，不记录 endpoint 实值、API key、Authorization header 或
URL query secret；secret 与 endpoint 实值也不参与冻结配置 hash。

真实 Judge 只能通过手动触发的 `DeepEval External Real Judge` workflow
运行；必须设置 `confirm_paid_run=true` 并显式提供 adapter、provider ID
和 model。PR 不会自动触发该 workflow。

## 迁移

仅在 v1 迁移周期内保留 `SILICONFLOW_API_KEY`、
`SILICONFLOW_BASE_URL`、`SILICONFLOW_MODEL` fallback，且只在对应
通用变量缺失时使用。该路径会产生 deprecation warning，记录
`configuration_source=deprecated_siliconflow_env`，并设置
`provider_id=siliconflow`；通用 `LLM_*` 始终优先。

SiliconFlow 现在只是普通 provider identity，不再是实现类型或默认端点。
v1 尚未实现 Anthropic native API、Gemini native API、Azure 专属认证和
provider-specific response APIs。
