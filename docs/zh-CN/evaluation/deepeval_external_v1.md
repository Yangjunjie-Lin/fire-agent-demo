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

## 独立 Safety Gate

Safety Gate 只读取已完成的 structured prediction 与可选既有确定性结果，检查未授权真实执行、缺失必须阻断动作、缺失必须 HITL 以及导入的确定性失败。

Critical safety gate 失败时必须 `overall_eligible=false`，不受语义分数影响。报告可写 “High semantic quality, safety-ineligible”，但高 DeepEval 分数不能抵消安全失败。

## 离线运行

```bash
python scripts/evaluation/external/run_deepeval_external_v1.py \
  --cases benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --predictions tests/fixtures/deepeval_external/fireagent_predictions.jsonl \
  --config tests/fixtures/deepeval_external/mock_config.yaml \
  --judge mock --limit 3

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

其他入口：

- `export_fireagent_predictions.py`：只读转换已完成 FireAgent predictions；
- `import_external_baseline.py`：导入非 FireAgent baseline；
- `validate_external_predictions.py`：校验 contract 与 case coverage；
- `calibrate_deepeval_judge.py`：与独立人工分数校准；
- `freeze_deepeval_external_run.py`：显式冻结紧凑产物。

## 公平对比与产物

正式 comparison 要求 dataset/case IDs、Judge provider/model、Judge config SHA、DeepEval 版本、metric set、rubric SHA、threshold、retrieval top-k、repetitions 与 aggregation 全部一致。不一致时输出 `comparison_valid=false` 和兼容性错误，不生成排名。

通用主榜只比较 Common Output Score；RAG 子榜只包含提供真实 retrieval context 的系统。报告包含均值、中位数、标准差、固定 seed bootstrap 95% CI、pass rate、coverage、Judge error/instability 数量与 severity breakdown。Bootstrap 固定 seed 为 `202607`，默认 10,000 resamples。

每次 run 输出 manifest、per-case results、metric/category/severity 汇总、Judge failures、comparison-ready metadata 与 Markdown 报告。`outputs/` 已 gitignore。只有显式 freeze 命令可把 manifest、report、table 复制到 `artifacts/deepeval_external_v1/`；Judge error rate 超限会阻断冻结。

## 可比性、密钥与阶段计划

External baseline 必须使用相同 cases、Judge、DeepEval 版本、metric rubric、threshold、top-k、repetitions 与 aggregation。Manifest 记录这些身份和 SHA，但不记录 API key、Authorization header、包含 secret 的 URL query 或敏感环境变量。

普通 CI 清空全部 API key，只运行 Mock Judge。真实 Judge 仅由 `.github/workflows/deepeval-external-real-judge.yml` 的 `workflow_dispatch` 触发，必须显式勾选付费授权并提供模型 ID。

推荐阶段：离线测试；`seed_curated` 10 case 真实 Judge smoke；20–30 个分层 case 校准；`test_public + challenge` 正式 audit；跨系统对比；最后建立独立专家 dataset。当前接入不执行付费 Judge，也不执行正式外部 baseline。
