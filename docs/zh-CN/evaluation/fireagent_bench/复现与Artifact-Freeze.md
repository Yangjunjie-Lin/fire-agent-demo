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

若 `behind_main=null` 或无法读取分支同步状态，Formal Freeze 必须 fail-closed，不能将未知状态按 `behind_main=0` 处理。若分支落后 `main`，Formal Preflight 返回 `formal_freeze_allowed=false`，原因应明确为 `branch_behind_main`；若同步状态未知，原因为 `branch_sync_status_unknown`。

Validation Report 的最终磁盘报告是 `evidence_closure_phase=final_candidate`。该报告只保存候选事实：`initial_evidence_bundle_valid`、`final_receipt_revalidation_passed`、`final_receipt_sha_bindings_passed`、`final_bundle_revalidation_required` 和 `receipt_evidence_candidate_complete`；不得提前声明 `final_bundle_revalidation_passed=true`、`formal_eligible=true` 或 `formal_receipt_evidence_complete=true`。最终 `evidence_bundle_valid`、`receipt_evidence_complete`、`formal_receipt_evidence_complete` 与 `formal_eligible` 由独立 Evidence Bundle Validator 从当前磁盘内容派生。`evidence_bundle_valid` 是技术证据链完整性，`formal_eligible` 额外要求 formal 执行类、干净起点和 `behind_main=0`。

Formal Freeze 使用**多目标整批事务发布**。Completion Receipt 生成后，其四个 bound files（含 Consistency Report）均不可再修改。Consistency Report 是 Receipt 生成前的最终磁盘一致性证据；Validation Report 是 Receipt 生成后的证据链报告，二者职责分离，避免循环 SHA 依赖。Formal 成功路径先写初始 Validation Report，再写最终候选 Validation Report（`evidence_closure_phase=final_candidate`），并在该候选报告写入后由 Evidence Bundle Validator 从磁盘独立派生最终 Bundle 状态和 Formal eligibility；最终验证后不得再写任何 bound file 或 Validation Report。成功 Validation Report 必须 `errors=[]`；`validation_passed=true` 且携带非空 errors 的报告会被 fail-closed 拒绝。`evidence_bundle_valid` 表示 Receipt 证据链在技术上完整；`formal_eligible` 还要求 `execution_class=formal`、干净起点、`behind_main=0` 以及最终 receipt/bundle 复验均通过；`behind_main=null` 不可视为 0。工程 E2E 功能评估器（`eval_end_to_end_functional.py`）是工程级完整流程回归指标，不是 FireAgent-Bench 正式论文主指标。`failed_preflight`、`lock_conflict`、`preparation_failed`、`rolled_back` 均拥有完整布尔字段与 exit-code 契约。Warning publish 状态不得停留在 pending Freeze 状态；cleanup-only warning 必须证明 Lock 已正常释放。`publish_status.json` 与 `freeze_run_status.json` 对发布、rollback、backup cleanup 和 lock 字段进行严格镜像比较。Publisher 内部 rollback cleanup、temp cleanup 和 lock release 异常必须转为结构化 Publish Report，不得逃逸并被误报为 `preparation_failed`。`item.rolled_back` 仅在该 item 真正恢复成功后设置；每个 destination 的 validation 状态独立计算。仅 **committed publish** 状态要求 Paper Manifest 携带当前 transaction ID，且必须满足完整已提交事务语义。`preparation_failed`、`lock_conflict`、成功 `rolled_back` 只要求 publish/freeze 当前 ID 一致，Paper 可保留上一事务身份。publish / freeze / completion 状态使用显式枚举，未知或拼写错误状态 fail-closed。成功 rollback 除恢复正式 destination 外，还必须删除当前 transaction 的 temp、backup 与 `.publish_failed_<transaction_id>` 残留。`rollback_failed` 保守视为 `formal_artifacts_modified=true`。所有 Publish Report（含 orchestration 异常兜底）使用统一完整字段契约（`build_publish_report()`）。若正式 Paper 文件存在但损坏，Consistency Validation 失败。状态文件 load report 使用 `payload_present`；`paper_manifest_present` / `paper_manifest_valid` 仅作为 Paper 外层字段。`publish_status.json` 为发布状态权威，freeze 镜像字段必须严格一致，不得用 `or` 合并。缺失/损坏状态 JSON 返回结构化 validation failure。`formal_execution_count=0` 为合法值。

Resource Ablation 生成 parent/effective 双重资源身份；effective SHA 绑定消融后有效资源 ID 集合与动态状态策略。资源 `formal_resource_eligible` 与实验 formal eligibility 分离。

产物清单：`artifacts/fireagent_bench_v1/paper/manifests/paper_artifact_manifest.json`。

勿使用已废弃的根路径 `scripts/evaluation/reproduce_paper_artifacts.py` 作为文档主入口。
