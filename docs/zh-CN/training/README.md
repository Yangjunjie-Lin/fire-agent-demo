# FireAgent 训练基础设施

离线优先的 SFT 数据准备与就绪门控训练启动器。
本轮只建立基础设施：**不**下载模型，**不**启动 GPU 训练。

## 目录

| 路径 | 作用 |
|---|---|
| `schemas/training_v1/config.schema.json` | Draft 2020-12 训练配置 schema |
| `configs/training/fireagent_sft_v1.example.yaml` | 示例配置（`base_model: null`）；正式运行可复制为 `fireagent_sft_v1.yaml` |
| `src/fire_agent_demo/training/` | 数据集构建与 launcher |
| `scripts/training/` | CLI 入口 |
| `data/training/` | 生成的 SFT JSONL 与 manifest |
| `outputs/training/` | checkpoint、日志、prediction 导出与评估 |

## 安全默认

- 禁止源 split：`test_public`、`test_private`、`challenge`、`seed_curated`
- 要求 `annotation.adjudicated=true`，且 `source_type` / `source_ref` 非空
- Assistant 目标只来自 **Gold** 的 `final_response` 与结构化标签
- 绝不把模型 `prediction` / `predictions` 当作训练目标
- `safety.real_world_execution_allowed` 必须保持 `false`

## 推荐命令

训练数据（将 example 复制为 `configs/training/fireagent_sft_v1.yaml`，或直接传 example 路径）：

```bash
python scripts/training/prepare_sft_dataset.py \
  --config configs/training/fireagent_sft_v1.yaml
```

训练预检：

```bash
python scripts/training/validate_training_readiness.py \
  --config configs/training/fireagent_sft_v1.yaml
```

Dry-run / preflight-only（不下载模型、不初始化大模型）：

```bash
python scripts/training/run_sft.py \
  --config configs/training/fireagent_sft_v1.example.yaml \
  --preflight-only

python scripts/training/run_sft.py \
  --config configs/training/fireagent_sft_v1.example.yaml \
  --dry-run
```

用**正式** FireAgent-Bench evaluator 评估 checkpoint：

```bash
python scripts/training/evaluate_checkpoint.py \
  --checkpoint outputs/training/fireagent_sft_v1/checkpoints \
  --dry-run
```

## 相关：场景评估与 freeze

Canonical Gold 评估（数据集即 cases；无 `--gold`）：

```bash
python scripts/run_scenario.py \
  --dataset benchmarks/fireagent_bench_v1/cases/test_public.jsonl \
  --evaluate \
  --output outputs/manual/test_public_evaluation.json
```

正式 freeze（干净已提交 HEAD，且不落后于 `main`）：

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

## 就绪报告字段

`validate_training_readiness.py` 输出：

- `training_infrastructure_ready`
- `training_data_ready`
- `model_resource_ready`
- `gpu_resource_ready`
- `can_start_training`
- `blockers`

仅当数据、本地 `base_model`、GPU/CUDA 与训练依赖（`transformers`、`datasets`、
`peft`、`accelerate`、`bitsandbytes`）全部就绪时，`can_start_training` 才为 true。
示例配置不会自动启动真实 QLoRA 训练。
