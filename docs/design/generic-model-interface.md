# Generic Model Interface

FireAgent supports a generic chat-model contract with an
`openai_compatible` adapter. This means compatibility with the OpenAI Chat
Completions protocol; it does not mean that only OpenAI is supported, and it
does not claim support for every LLM vendor.

The three identities are separate:

```text
interface    = ChatModelClient / ChatModelResponse
adapter      = transport protocol, currently openai_compatible
provider_id  = endpoint or service identity, such as openai, siliconflow,
               openrouter, deepseek, or custom
```

`ChatModelClient` is the complete interface: every factory adapter implements
both synchronous `chat()` and asynchronous `achat()`, returning the same stable
`ChatModelResponse` shape. An adapter that implements only one half is not a
valid `ChatModelClient`.

Any service that implements compatible Chat Completions can be selected by
configuration. Agent Brain does not branch on provider names:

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

`LLM_API_KEY` and `LLM_MODEL` are mandatory for `llm_api`. `LLM_BASE_URL`
may be empty only when the OpenAI SDK default endpoint is intended. Missing or
invalid configuration fails closed to the deterministic Agent Brain. No
endpoint or model is inferred from the model name.

`LLM_ENABLE_THINKING` and `LLM_THINKING_BUDGET` are compatibility conveniences.
They are converted into `extra_body`; they are not provider-specific fields in
the shared contract. Reproducibility metadata recursively sanitizes
`extra_body`: safe inference controls such as `enable_thinking`,
`thinking_budget`, `response_format`, and `seed` remain, while credential keys,
authorization text, URL queries, secret wrappers, and arbitrary object
representations are redacted.

Agent Brain metadata records `llm_adapter`, `llm_provider`, `llm_model`,
`llm_configuration_source`, `llm_stream`, and `llm_max_retries`. It never
records the API key or authorization headers. Its decision Schema, action
catalog enforcement, deterministic fallback, Safety/HITL authority, Final
Gate, and `real_world_execution_allowed=false` invariant are unchanged.

## Credential isolation

DeepEval External Judge uses a separate identity and credentials:

```dotenv
DEEPEVAL_JUDGE_ADAPTER=openai_compatible
DEEPEVAL_JUDGE_PROVIDER_ID=custom
DEEPEVAL_JUDGE_API_KEY=...
DEEPEVAL_JUDGE_BASE_URL=https://judge.example/v1
DEEPEVAL_JUDGE_MODEL=provider/judge-model
```

The Judge never reads `LLM_API_KEY`, `LLM_BASE_URL`, or `LLM_MODEL`. It wraps
the shared transport behind `DeepEvalBaseLLM` and remains outside the online
pipeline. Construction is lazy: Judge credentials and the shared SDK transport
are resolved only by `load_model()`, `generate()`, or `a_generate()`. Offline
CI uses `adapter: mock` and performs no network calls.

Retry ownership is intentionally different by context. Agent Brain
`LLM_MAX_RETRIES` is a bounded SDK/transport retry. DeepEval
`judge.max_retries` is the evaluator-level metric retry budget, so a value of
2 permits at most three evaluator attempts. The shared transport created for a
DeepEval Judge always has `max_retries=0`; there is no multiplicative SDK retry
layer.

DeepEval manifests record `judge_adapter`, `judge_provider_id`, `judge_model`,
and `judge_config_sha256`. The v1 `judge_provider` manifest field is a
deprecated compatibility alias of `judge_provider_id`; unequal values are
invalid, comparison and cache identity use `judge_provider_id`, and the alias
will be removed in schema v2. Redacted config may record the environment-variable
label for the endpoint, but never the endpoint value, API key, Authorization
header, or a URL query secret. Secret and endpoint values do not affect the
frozen configuration hash.

Use the manually dispatched `DeepEval External Real Judge` workflow for a real
Judge. It requires `confirm_paid_run=true` plus explicit adapter, provider ID,
and model inputs. Pull requests never trigger that workflow.

## Migration

For one v1 migration cycle only, `SILICONFLOW_API_KEY`,
`SILICONFLOW_BASE_URL`, and `SILICONFLOW_MODEL` are fallback variables when
the corresponding generic values are absent. This path emits a deprecation
warning, records `configuration_source=deprecated_siliconflow_env`, and uses
`provider_id=siliconflow`. Generic `LLM_*` values always win.

SiliconFlow is now one configurable provider identity, not the implementation
type or default endpoint. Native Anthropic, Gemini, Azure-specific
authentication, and provider-specific response APIs are not implemented in v1.


## Required topic coverage

- adapter provider_id distinction
- lazy loading
- secret redaction
- unsupported native provider API
- interface_version: v1
