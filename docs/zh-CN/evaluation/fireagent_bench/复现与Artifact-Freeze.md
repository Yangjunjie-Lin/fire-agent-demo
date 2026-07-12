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

Formal Freeze 使用**多目标整批事务发布**：任一 required destination 发布或验证失败将回滚整个 batch。`paper_artifact_manifest.json` 仅记录 Artifact 内容验证（`artifact_validation_status`），整体 Freeze 完成状态以 `freeze_run_status.json` 为准；`publish_status.json` 记录事务发布；`freeze_completion_receipt.json` 仅在最终磁盘一致性验证通过后生成。Consistency Validator 从磁盘读取三份状态文件（`validated_from_disk=true`），publish 前由 orchestration 预写 `publish_transaction_id`。合法数值 `0.0` 不会被当作缺失。

Resource Ablation 生成 parent/effective 双重资源身份；effective SHA 绑定消融后有效资源 ID 集合与动态状态策略。资源 `formal_resource_eligible` 与实验 formal eligibility 分离。

产物清单：`artifacts/fireagent_bench_v1/paper/manifests/paper_artifact_manifest.json`。

勿使用已废弃的根路径 `scripts/evaluation/reproduce_paper_artifacts.py` 作为文档主入口。
