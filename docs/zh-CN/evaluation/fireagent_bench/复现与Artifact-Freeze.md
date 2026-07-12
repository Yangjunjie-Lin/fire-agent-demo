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

Formal Freeze 使用**多目标整批事务发布**。Freeze Completion Receipt 绑定四类状态文件的磁盘原始字节 SHA-256；Receipt 写入后若任一被绑定状态文件被修改，Receipt 即失效。Receipt 验证失败会优先重写最终 Freeze 状态为 `failed_receipt_validation`、重新运行磁盘 Consistency Validation 并返回非零，同时保留 `publish_status=passed`；无效 Receipt 删除与 `freeze_completion_receipt_validation.json` 写入属于辅助证据操作，其 I/O 失败不会阻止上述核心失败闭环，但会被结构化记录。四个 bound files 必须指向 canonical 文件：Artifact Manifest 为预期正式文件，Publish Status / Freeze Run Status / Consistency Report 为本次 `run_root` 下固定文件名；四个 bound files 必须各自携带非空且与 Receipt 一致的 transaction ID。Consistency 状态文件加载器对非法 UTF-8 fail-closed，不抛出未处理 `UnicodeDecodeError`。Receipt `schema_valid` 覆盖完整顶层与 binding 结构契约（`header_schema_valid`、`binding_schema_valid`、`semantic_validation_passed`）。`transactional_publish_one()` 透传 `transaction_id` 与 `lock_path`，返回完整 batch-level Publish Report 并提供 `item` 别名。`failed_preflight`、`lock_conflict`、`preparation_failed`、`rolled_back` 均拥有完整布尔字段与 exit-code 契约。Warning publish 状态不得停留在 pending Freeze 状态；cleanup-only warning 必须证明 Lock 已正常释放。`publish_status.json` 与 `freeze_run_status.json` 对发布、rollback、backup cleanup 和 lock 字段进行严格镜像比较。Publisher 内部 rollback cleanup、temp cleanup 和 lock release 异常必须转为结构化 Publish Report，不得逃逸并被误报为 `preparation_failed`。`item.rolled_back` 仅在该 item 真正恢复成功后设置；每个 destination 的 validation 状态独立计算。仅 **committed publish** 状态要求 Paper Manifest 携带当前 transaction ID，且必须满足完整已提交事务语义。`preparation_failed`、`lock_conflict`、成功 `rolled_back` 只要求 publish/freeze 当前 ID 一致，Paper 可保留上一事务身份。publish / freeze / completion 状态使用显式枚举，未知或拼写错误状态 fail-closed。成功 rollback 除恢复正式 destination 外，还必须删除当前 transaction 的 temp、backup 与 `.publish_failed_<transaction_id>` 残留。`rollback_failed` 保守视为 `formal_artifacts_modified=true`。所有 Publish Report（含 orchestration 异常兜底）使用统一完整字段契约（`build_publish_report()`）。若正式 Paper 文件存在但损坏，Consistency Validation 失败。状态文件 load report 使用 `payload_present`；`paper_manifest_present` / `paper_manifest_valid` 仅作为 Paper 外层字段。`publish_status.json` 为发布状态权威，freeze 镜像字段必须严格一致，不得用 `or` 合并。缺失/损坏状态 JSON 返回结构化 validation failure。`formal_execution_count=0` 为合法值。

Resource Ablation 生成 parent/effective 双重资源身份；effective SHA 绑定消融后有效资源 ID 集合与动态状态策略。资源 `formal_resource_eligible` 与实验 formal eligibility 分离。

产物清单：`artifacts/fireagent_bench_v1/paper/manifests/paper_artifact_manifest.json`。

勿使用已废弃的根路径 `scripts/evaluation/reproduce_paper_artifacts.py` 作为文档主入口。
