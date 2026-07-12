# 复现与 Artifact-Freeze

中文摘要。完整说明见 [reproducibility.md](../../../en/evaluation/fireagent_bench/reproducibility.md)。

## 唯一正式 freeze 入口

```bash
python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --preflight-only \
  --require-clean-start

python scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py \
  --config configs/experiments/paper_v1.yaml \
  --require-clean-start \
  --verify-deterministic
```

要求：干净已提交 HEAD，且不落后于 `main`。不调用付费 LLM API。

Formal Freeze 使用**多目标整批事务发布**。仅 **committed publish** 状态要求 Paper Manifest 携带当前 transaction ID，且必须满足完整已提交事务语义（`publish_completed=true`、`formal_artifacts_modified=true`、`post_publish_validation_passed=true`、无 rollback 标志、artifact validation 通过、三方 transaction ID 一致）。`preparation_failed`、`lock_conflict`、成功 `rolled_back` 只要求 publish/freeze 当前 ID 一致，Paper 可保留上一事务身份。publish / freeze / completion 状态使用显式枚举，未知或拼写错误状态 fail-closed。成功 rollback 除恢复正式 destination 外，还必须删除当前 transaction 的 temp、backup 与 `.publish_failed_<transaction_id>` 残留。`rollback_failed` 保守视为 `formal_artifacts_modified=true`。所有 Publish Report（含 orchestration 异常兜底）使用统一完整字段契约（`build_publish_report()`）。若正式 Paper 文件存在但损坏，Consistency Validation 失败。状态文件 load report 使用 `payload_present`；`paper_manifest_present` / `paper_manifest_valid` 仅作为 Paper 外层字段。`publish_status.json` 为发布状态权威，freeze 镜像字段必须严格一致，不得用 `or` 合并。缺失/损坏状态 JSON 返回结构化 validation failure。`formal_execution_count=0` 为合法值。

Resource Ablation 生成 parent/effective 双重资源身份；effective SHA 绑定消融后有效资源 ID 集合与动态状态策略。资源 `formal_resource_eligible` 与实验 formal eligibility 分离。

产物清单：`artifacts/fireagent_bench_v1/paper/manifests/paper_artifact_manifest.json`。

勿使用已废弃的根路径 `scripts/evaluation/reproduce_paper_artifacts.py` 作为文档主入口。
