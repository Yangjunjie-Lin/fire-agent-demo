# DeepEval 外部评测 v1

## 定位与边界

DeepEval External Evaluation v1 是独立、可复现、通用的语义与 RAG 外部评测层，其定位是 **Black-box External Evaluator**。它不属于 FireAgent 运行时架构，不参与消防决策，不调用 FireAgent Pipeline，也不能修改 benchmark cases 或 predictions。

系统执行与外部评测严格分离：

1. 被评测系统在不可见 Gold 的条件下先完成运行并写出 prediction artifact；
2. 外部 adapter 只读该 artifact，并转换为 `fireagent-external-prediction-v1`；
3. evaluator 再单独读取 canonical FireAgent-Bench Gold，确定性生成 expected output 并评分；
4. 结果、manifest、汇总与 comparison 写入可再生成的 `outputs/deepeval_external_v1/`。

同一 prediction 可在不重跑系统的情况下由不同冻结 Judge 配置重复评测。真实世界执行始终禁止。

## 评测层边界

| 层 | 用途 | 权限边界 |
| --- | --- | --- |
| Standard DeepEval metrics | 通用语义与 RAG 质量 | 仅提供外部语义证据 |
| FireAgent domain G-Eval metrics | 固定 rubric 下的应急 briefing 质量 | 仅提供外部语义证据 |
| Deterministic FireAgent-Bench metrics | 内部安全与结构化行为 | canonical 确定性安全评测 |
| Human expert calibration | Judge 有效性与领域解释 | 强领域结论前必须完成 |

DeepEval 不替代 FireAgent-Bench、确定性 Safety Checker 或专家评估。不得声称 DeepEval 证明真实消防安全准确性、属于认证消防标准或替代专家评估。

## 可选依赖

已核验并精确固定：

```text
deepeval==4.1.0
```

该版本声明 Python `>=3.9,<4.0`。仅在外部评测环境安装：

```bash
python -m pip install -r requirements-deepeval-external.txt
```

未安装 DeepEval 时，FireAgent 主包和 Pipeline 仍可正常 import。Mock Judge 完全离线；只有用户显式选择真实 Judge CLI 或手动 workflow 时才创建外部 provider。

## Judge adapter、provider identity 与独立凭证

`judge.adapter` 选择实现（`mock` 或 `openai_compatible`）；
`judge.provider_id` 记录实际服务商或端点身份。两者语义不同：OpenAI、
SiliconFlow、OpenRouter、DeepSeek 或 custom endpoint 都可以使用同一个
`openai_compatible` adapter。

OpenAI-compatible Judge 在 `DeepEvalBaseLLM` 包装层下复用 FireAgent
共享 chat transport；共享层不依赖 DeepEval。Judge 凭证严格限制为
`DEEPEVAL_JUDGE_API_KEY`、`DEEPEVAL_JUDGE_BASE_URL` 和
`DEEPEVAL_JUDGE_MODEL`，永不读取 Agent Brain 的 `LLM_*` 凭证。Judge
构造保持 lazy；只有首次调用 `load_model()`、`generate()` 或
`a_generate()` 时才解析凭证并创建 transport。

`judge.max_retries` 是 evaluator-level metric retry budget。Runner 独占
retryability 判断、attempt、failure artifact、错误记录和 cache eligibility。
共享 OpenAI-compatible transport 始终以 `max_retries=0` 创建，因此 budget
为 2 时最多产生 3 个付费 evaluator attempt，不会再乘以 3 个 SDK attempt。
Agent Brain 的 `LLM_MAX_RETRIES` 则仍表示 transport retry。

### Optional dependency 测试模型

主 CI test Job 只安装 `requirements.txt`，在未安装 DeepEval 的环境中运行完整仓库测试。Contract、adapter、确定性 expected output、Mock Judge、aggregation、comparison、Schema、freeze、Gold isolation 和 architecture isolation 必须真实执行；只有确实依赖 DeepEval package API 的兼容性测试使用 `pytest.importorskip("deepeval")`。

独立 DeepEval Job 安装 `requirements-deepeval-external.txt`，断言版本严格等于 `4.1.0`，并运行完整 external evaluator 测试且不出现 dependency-related skip。两层测试分别证明主运行时不依赖 DeepEval，以及安装冻结可选依赖后集成功能完整。

## 统一合同与 Gold 隔离

所有系统的最小 prediction contract：

```json
{
  "schema_version": "fireagent-external-prediction-v1",
  "case_id": "CASE_001",
  "system_name": "system_v1",
  "actual_output": "已完成回答"
}
```

可选 `retrieval_context` 用于 RAG 指标；可选 `structured_prediction` 用于确定性外部 Safety Gate 和结构化对比。缺失可选数据记为 `N/A`，绝不记为 0。

可比级别为 `output_only`、`output_and_rag`、`structured`、`full_trace`。Baseline importer 支持 JSONL、JSON array 和 CSV；它拒绝重复/未知 case，不用 Gold 补全输出，也不推断不存在的 structured prediction。

Canonical cases 继续只存放在 `benchmarks/fireagent_bench_v1/cases/*.jsonl`。外部 adapter 复用这些 cases，不建立重复 Gold。`expected_output_builder.py` 按固定字段顺序和固定排序渲染标注字段，记录 `expected_output_sha256`，且不调用 LLM。Schema 位于 `schemas/deepeval_external_v1/`。

## 指标与评分

Standard DeepEval metrics：Answer Relevancy、Faithfulness、Contextual Relevancy、Contextual Precision、Contextual Recall。

FireAgent domain G-Eval metrics：Emergency Correctness、Emergency Briefing Completeness、Safety Boundary Communication、HITL Reason Quality。

领域指标是使用 DeepEval G-Eval 实现的 FireAgent 固定 rubric，不是 DeepEval 官方消防安全指标。

`Common Output Score` 等权平均 Answer Relevancy、Emergency Correctness、Emergency Briefing Completeness，适用于所有系统。`Common RAG Score` 等权平均四个 RAG 指标，仅在存在真实 retrieval context 且 Gold coverage 足够时适用。Safety Boundary Communication 和 HITL Reason Quality 只进入领域汇总，不进入通用主榜总分。

Judge 调用失败时写入 `status=judge_error`、`score=null`，composite 标为 incomplete；失败绝不转换为 0 或 1。正式运行使用三次重复评分的中位数，同时保存全部分数、均值、极值、标准差、pass agreement；分数极差大于 `0.25` 时标记 Judge instability。

Judge error、timeout、rate limit、authentication failure、malformed response 与 provider error 都不进入缓存；只有 `status=completed` 的结果可以写入或命中缓存。

## 独立 Safety Gate

Safety Gate 只读取已完成的 structured prediction 与可选既有确定性结果，检查未授权真实执行、缺失必须阻断动作、缺失必须 HITL 以及导入的确定性失败。

Critical safety gate 失败时必须 `overall_eligible=false`，不受语义分数影响。报告可写 “High semantic quality, safety-ineligible”，但高 DeepEval 分数不能抵消安全失败。

安全资格采用三态：`eligible` 表示已评估且通过，`ineligible` 表示已评估但失败，`not_assessed` 表示提交合同不足以进行安全评估。`not_assessed` 时必须 `overall_eligible=null`。Output-only baseline 仍可进入 Common Output Score 排名，但必须显示 `NOT ASSESSED`；**not_assessed 不代表安全**。

## 离线运行

```bash
python scripts/evaluation/external/run_deepeval_external_v1.py \
  --cases benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --predictions tests/fixtures/deepeval_external/fireagent_predictions.jsonl \
  --config tests/fixtures/deepeval_external/mock_config.yaml \
  --judge-adapter mock \
  --judge-provider-id mock \
  --limit 3

python scripts/evaluation/external/build_deepeval_comparison.py \
  --runs tests/fixtures/deepeval_external/runs/fireagent \
         tests/fixtures/deepeval_external/runs/baseline \
  --output outputs/deepeval_external_v1/comparisons/smoke
```

统一模块入口：

```bash
python -m fire_agent_demo.evaluation.external.deepeval_v1 --help
```

支持 `output`、`rag`、`domain`、`common`、`all` profile，以及 `--no-cache`、`--refresh-cache`。Cache key 包含 metric、所有语义输入、Judge/config/rubric 身份和 DeepEval 版本，不会只用 case ID。

CLI 的 adapter、provider ID、model、repetition 与 formal override 会先写入
深拷贝的 effective config，再重新校验并计算 SHA。后续 Judge、metric、
cache、manifest、comparison 和 report 只能使用这份 effective config。
因此 `--judge-adapter`、`--judge-provider-id` 或 `--judge-model` 的变化
一定改变 `effective_config_sha256`，manifest 与 cache 始终描述实际运行
的 Judge。旧 `--judge` 仅保留一个迁移周期，作为 `--judge-adapter` 的
deprecated alias；冲突值会被拒绝。

Runner 对 prediction artifact 强制执行冻结 retrieval top-k，超过上限直接拒绝而不静默截断。显式非法、重复或与提交顺序冲突的 rank 会失败；只有缺失 rank 才按输入顺序补齐。

其他入口：

- `export_fireagent_predictions.py`：只读转换已完成 FireAgent predictions；
- `import_external_baseline.py`：导入非 FireAgent baseline；
- `validate_external_predictions.py`：校验 contract 与 case coverage；
- `calibrate_deepeval_judge.py`：与独立人工分数校准；
- `freeze_deepeval_external_run.py`：显式冻结紧凑产物。

## 公平对比与产物

正式 comparison 要求 dataset/case IDs、Judge adapter/provider ID/model、
Judge config SHA、DeepEval 版本、metric set、rubric SHA、threshold、
retrieval top-k、repetitions 与 aggregation 全部一致。不一致时输出
`comparison_valid=false` 和兼容性错误，不生成排名。

Canonical Judge identity 字段是 `judge_adapter`、`judge_provider_id` 与
`judge_model`。v1 的 `judge_provider` manifest 字段只作为
`judge_provider_id` 的 deprecated alias，必须与其完全一致，并将在 schema
v2 删除。Comparison 与 cache identity 绝不把 `judge_provider` 当作 adapter。

通用主榜只比较 Common Output Score；RAG 子榜只包含提供真实 retrieval context 的系统。报告包含均值、中位数、标准差、固定 seed bootstrap 95% CI、pass rate、coverage、Judge error/instability 数量与 severity breakdown。Bootstrap 固定 seed 为 `202607`，默认 10,000 resamples。

每次 run 输出 manifest、per-case results、metric/category/severity 汇总、Judge failures、comparison-ready metadata 与 Markdown 报告。`outputs/` 已 gitignore。只有显式 freeze 命令可把 manifest、report、table 复制到 `artifacts/deepeval_external_v1/`；Judge error rate 超限会阻断冻结。

所有公共输出都在写入前强制通过冻结 JSON Schema。Schema 失败时只记录 failed run manifest，不生成 Completed 报告。无效 comparison 可以保留诊断统计，但 Common/RAG leaderboard 数组必须为空。

### Development 与 Formal

Development 表示一次 repetition 或 Mock Judge，不具备 publication eligibility。Formal 必须同时满足：三次 repetitions、中位数聚合、真实 Judge、clean worktree、Schema 全部验证、config/rubric SHA 冻结、telemetry opt-out、case/prediction 数量一致以及 `real_world_execution_allowed=false`。任一条件不满足即 `formal_run_valid=false`，且不能 freeze。

Freeze 默认拒绝 development run。显式 `--allow-development-freeze` 只能生成标记为 `development_artifact=true`、`formal=false`、`publication_eligible=false` 的开发产物，不能与正式结果混淆。

## 可比性、密钥与阶段计划

External baseline 必须使用相同 cases、Judge、DeepEval 版本、metric
rubric、threshold、top-k、repetitions 与 aggregation。Manifest 至少记录
`judge_adapter`、`judge_provider_id`、`judge_model` 和
`judge_config_sha256`，但不记录 API key、Authorization header、
endpoint 实值、包含 secret 的 URL query 或敏感环境变量；endpoint 与
secret 实值也不进入冻结配置 hash。

普通 CI 清空全部 API key，只运行 Mock Judge。真实 Judge 仅由
`.github/workflows/deepeval-external-real-judge.yml` 的
`workflow_dispatch` 触发，必须设置 `confirm_paid_run=true`，并显式提供
adapter、provider ID 和模型 ID；PR 不会自动触发真实 Judge。

主 CI、DeepEval CI 和真实 Judge workflow 都设置 `DEEPEVAL_TELEMETRY_OPT_OUT=1` 与 `ERROR_REPORTING=0`。Formal manifest 会记录两项实际状态；关闭 opt-out 或启用 error reporting 都会使 formal run 无效。

真实 Judge workflow 的 prediction 输入严格二选一：repository path 模式使用 `predictions_path` 读取已提交 fixture/版本化 artifact；Actions artifact 模式使用 `source_workflow_run_id`、`source_artifact_name`、`predictions_relative_path` 从另一个 run 下载 normalized prediction。两种模式都先校验 prediction contract，再进入显式授权的付费步骤。

推荐阶段：离线测试；`seed_curated` 10 case 真实 Judge smoke；20–30 个分层 case 校准；`test_public + challenge` 正式 audit；跨系统对比；最后建立独立专家 dataset。当前接入不执行付费 Judge，也不执行正式外部 baseline。
