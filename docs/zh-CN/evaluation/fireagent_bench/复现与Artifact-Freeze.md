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

Formal Freeze 使用**多目标整批事务发布**：任一 required destination 发布或验证失败将回滚整个 batch；单目标原子替换不等于整个 Freeze 原子发布。`freeze_run_status.json` 记录真实 `publish_*` / `rollback_*` 字段，不得仅凭 `execution_class` 推断。publish 后运行 `freeze_status_consistency_validator`；失败 → `failed_status_consistency`。cleanup/lock 警告（`failed_cleanup` / `failed_lock_cleanup`）不得记为完整 freeze 成功。已提交的 `test_status.md` 可能对当前 HEAD 过时；clean formal freeze 前勿当作当前证据。工程证据见 `outputs/manual/final_formal_readiness_test_status.json`。

Resource Ablation 生成 parent/effective 双重资源身份；effective SHA 绑定消融后有效资源 ID 集合与动态状态策略。资源 `formal_resource_eligible` 与实验 formal eligibility 分离。

产物清单：`artifacts/fireagent_bench_v1/paper/manifests/paper_artifact_manifest.json`。

勿使用已废弃的根路径 `scripts/evaluation/reproduce_paper_artifacts.py` 作为文档主入口。
