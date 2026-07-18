"""Contract: foundation-model SFT/QLoRA training is out of project scope."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_DIRS = (
    "src/fire_agent_demo/training",
    "scripts/training",
    "configs/training",
    "schemas/training_v1",
    "tests/training",
    "docs/en/training",
    "docs/zh-CN/training",
    "data/training",
    "outputs/training",
)

# Fixed LLM-training terms only — not generic "training" (e.g. firefighter training).
README_FORBIDDEN_TERMS = (
    "QLoRA",
    "run_sft.py",
    "prepare_sft_dataset.py",
    "training_infrastructure_ready",
    "validate_training_readiness",
    "evaluate_checkpoint.py",
    "fireagent_sft_v1",
    "fireagent-training-v1",
)


def test_training_directories_absent() -> None:
    for relative in FORBIDDEN_DIRS:
        path = REPO_ROOT / relative
        assert not path.exists(), f"out-of-scope training path must not exist: {relative}"


def test_readme_has_no_llm_finetuning_terms() -> None:
    for name in ("README.md", "README.zh-CN.md"):
        text = (REPO_ROOT / name).read_text(encoding="utf-8")
        for term in README_FORBIDDEN_TERMS:
            assert term not in text, f"{name} must not mention {term!r}"


def test_readme_states_no_foundation_model_finetuning() -> None:
    en = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    zh = (REPO_ROOT / "README.zh-CN.md").read_text(encoding="utf-8")
    assert "does not train or fine-tune foundation language models" in en
    assert "不训练或微调基础大语言模型" in zh
