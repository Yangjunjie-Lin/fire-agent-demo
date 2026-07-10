"""Training launcher: config validation, readiness gates, dry-run / preflight.

Real QLoRA/PEFT/Transformers training is planned but not started unless every
readiness gate passes. This module never downloads models by default and never
initializes large models during dry-run or preflight-only modes.
"""

from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
from typing import Any

DEFAULT_SCHEMA_PATH = (
    Path(__file__).resolve().parents[3]
    / "schemas"
    / "training_v1"
    / "config.schema.json"
)

TRAINING_DEPENDENCIES = (
    "transformers",
    "datasets",
    "peft",
    "accelerate",
    "bitsandbytes",
)


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def load_training_config(path: str | Path) -> dict[str, Any]:
    config_path = Path(path)
    text = config_path.read_text(encoding="utf-8")
    if config_path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml
        except ImportError as exc:  # pragma: no cover
            raise ImportError("PyYAML is required to load training YAML configs") from exc
        payload = yaml.safe_load(text)
    else:
        payload = json.loads(text)
    if not isinstance(payload, dict):
        raise ValueError(f"training config must be a mapping: {config_path}")
    return payload


def validate_training_config(
    config: dict[str, Any],
    *,
    schema_path: Path | None = None,
) -> list[str]:
    """Validate config against Draft 2020-12 schema. Returns error strings."""
    path = schema_path or DEFAULT_SCHEMA_PATH
    schema = json.loads(path.read_text(encoding="utf-8"))
    try:
        from jsonschema import Draft202012Validator
    except ImportError:
        return ["jsonschema_required_for_config_validation"]
    validator = Draft202012Validator(schema)
    return sorted(
        f"{'.'.join(str(p) for p in err.path) or '<root>'}: {err.message}"
        for err in validator.iter_errors(config)
    )


def _module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def check_training_dependencies() -> dict[str, Any]:
    present = {name: _module_available(name) for name in TRAINING_DEPENDENCIES}
    missing = [name for name, ok in present.items() if not ok]
    return {
        "dependencies": present,
        "missing": missing,
        "all_present": not missing,
    }


def check_gpu_resource() -> dict[str, Any]:
    cuda_visible = os.environ.get("CUDA_VISIBLE_DEVICES")
    info: dict[str, Any] = {
        "cuda_visible_devices": cuda_visible,
        "torch_available": _module_available("torch"),
        "cuda_available": False,
        "device_count": 0,
        "device_names": [],
    }
    if not info["torch_available"]:
        return info
    try:
        import torch

        info["cuda_available"] = bool(torch.cuda.is_available())
        if info["cuda_available"]:
            info["device_count"] = int(torch.cuda.device_count())
            info["device_names"] = [
                torch.cuda.get_device_name(i) for i in range(info["device_count"])
            ]
    except Exception as exc:  # pragma: no cover - defensive
        info["error"] = str(exc)
    return info


def _resolve_path(root: Path, value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else root / path


def _dir_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".fireagent_write_probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def _dataset_ready(config: dict[str, Any], repo_root: Path) -> dict[str, Any]:
    data_cfg = dict(config.get("data") or {})
    output_dir = _resolve_path(repo_root, str(data_cfg.get("output_dir") or ""))
    train_path = output_dir / "train.jsonl"
    val_path = output_dir / "validation.jsonl"
    manifest_path = output_dir / "dataset_manifest.json"
    quality_path = output_dir / "data_quality_report.json"

    blockers: list[str] = []
    if not train_path.is_file():
        blockers.append("train_jsonl_missing")
    if not val_path.is_file():
        blockers.append("validation_jsonl_missing")
    if not manifest_path.is_file():
        blockers.append("dataset_manifest_missing")

    leakage_detected = False
    training_data_ready_flag = False
    sample_counts = {"train": 0, "validation": 0}

    if quality_path.is_file():
        quality = json.loads(quality_path.read_text(encoding="utf-8"))
        leakage_detected = bool(quality.get("leakage_detected"))
        training_data_ready_flag = bool(quality.get("training_data_ready"))
        if leakage_detected:
            blockers.append("leakage_detected")
    else:
        blockers.append("data_quality_report_missing")

    if train_path.is_file():
        sample_counts["train"] = sum(
            1 for line in train_path.read_text(encoding="utf-8").splitlines() if line.strip()
        )
        if sample_counts["train"] <= 0:
            blockers.append("train_split_empty")
    if val_path.is_file():
        sample_counts["validation"] = sum(
            1 for line in val_path.read_text(encoding="utf-8").splitlines() if line.strip()
        )

    if not training_data_ready_flag:
        blockers.append("approved_adjudicated_training_data_missing")

    return {
        "output_dir": str(output_dir),
        "train_path": str(train_path),
        "validation_path": str(val_path),
        "manifest_path": str(manifest_path),
        "sample_counts": sample_counts,
        "leakage_detected": leakage_detected,
        "training_data_ready": training_data_ready_flag and not blockers,
        "blockers": blockers,
    }


def assess_training_readiness(
    config: dict[str, Any],
    *,
    repo_root: Path | None = None,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Return machine-readable readiness gates for training start."""
    root = repo_root or _repo_root()
    blockers: list[str] = []

    schema_errors = validate_training_config(config, schema_path=schema_path)
    if schema_errors:
        blockers.append("config_schema_invalid")

    # Infrastructure code + schema exist once this package is importable.
    training_infrastructure_ready = True

    model_cfg = dict(config.get("model") or {})
    base_model = model_cfg.get("base_model")
    model_resource_ready = isinstance(base_model, str) and bool(base_model.strip())
    if not model_resource_ready:
        blockers.append("base_model_not_configured")

    deps = check_training_dependencies()
    if not deps["all_present"]:
        blockers.append("training_python_dependencies_missing")

    gpu = check_gpu_resource()
    gpu_resource_ready = bool(gpu.get("cuda_available")) and int(gpu.get("device_count") or 0) > 0
    if not gpu_resource_ready:
        blockers.append("gpu_not_available")

    dataset = _dataset_ready(config, root)
    training_data_ready = bool(dataset.get("training_data_ready"))
    blockers.extend(dataset.get("blockers") or [])

    output_cfg = dict(config.get("output") or {})
    for key in ("checkpoint_dir", "logs_dir", "prediction_export_dir"):
        raw = output_cfg.get(key)
        if not raw:
            blockers.append(f"{key}_missing")
            continue
        path = _resolve_path(root, str(raw))
        if not _dir_writable(path):
            blockers.append(f"{key}_not_writable")

    safety = dict(config.get("safety") or {})
    if safety.get("real_world_execution_allowed") is True:
        blockers.append("real_world_execution_must_be_false")

    # Deduplicate while preserving order.
    seen: set[str] = set()
    unique_blockers: list[str] = []
    for item in blockers:
        if item not in seen:
            seen.add(item)
            unique_blockers.append(item)

    can_start_training = (
        training_infrastructure_ready
        and training_data_ready
        and model_resource_ready
        and gpu_resource_ready
        and deps["all_present"]
        and not schema_errors
        and "real_world_execution_must_be_false" not in unique_blockers
        and not any(b.endswith("_not_writable") for b in unique_blockers)
    )

    return {
        "training_infrastructure_ready": training_infrastructure_ready,
        "training_data_ready": training_data_ready,
        "model_resource_ready": model_resource_ready,
        "gpu_resource_ready": gpu_resource_ready,
        "can_start_training": can_start_training,
        "blockers": unique_blockers,
        "schema_errors": schema_errors,
        "dependencies": deps,
        "gpu": gpu,
        "dataset": dataset,
        "model_download_attempted": False,
        "large_model_initialized": False,
    }


def run_preflight(
    config: dict[str, Any],
    *,
    repo_root: Path | None = None,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Validate config and readiness without downloading or loading models."""
    readiness = assess_training_readiness(
        config, repo_root=repo_root, schema_path=schema_path
    )
    readiness["mode"] = "preflight"
    readiness["model_download_attempted"] = False
    readiness["large_model_initialized"] = False
    return readiness


def run_training(
    config: dict[str, Any],
    *,
    repo_root: Path | None = None,
    schema_path: Path | None = None,
    dry_run: bool = False,
    preflight_only: bool = False,
    allow_model_download: bool = False,
) -> dict[str, Any]:
    """Gate real training behind readiness. Dry-run / preflight never load models."""
    if allow_model_download:
        raise ValueError(
            "allow_model_download is disabled for this infrastructure release; "
            "configure a local base_model path instead"
        )

    readiness = run_preflight(
        config, repo_root=repo_root, schema_path=schema_path
    )

    result: dict[str, Any] = {
        "status": "preflight_only" if preflight_only else ("dry_run" if dry_run else "refused"),
        "readiness": readiness,
        "training_started": False,
        "model_download_attempted": False,
        "large_model_initialized": False,
        "planned_stack": [
            "transformers",
            "peft",
            "qlora",
            "accelerate",
            "bitsandbytes",
        ],
    }

    if preflight_only:
        result["status"] = "preflight_ok" if not readiness["schema_errors"] else "preflight_failed"
        return result

    if dry_run:
        result["status"] = "dry_run_ok"
        result["notes"] = (
            "Dry-run completed without downloading models or initializing large models. "
            "QLoRA/PEFT/Transformers training remains planned until readiness passes."
        )
        return result

    if not readiness.get("can_start_training"):
        result["status"] = "refused_not_ready"
        result["notes"] = "Refusing to start training until all readiness gates pass."
        return result

    # Real training path is intentionally not implemented in this release.
    # Keeping this branch explicit avoids accidental no-op "success".
    result["status"] = "not_implemented"
    result["notes"] = (
        "Readiness passed, but live QLoRA training execution is not enabled in this "
        "infrastructure stub. Wire Transformers+PEFT trainer here when resources are ready."
    )
    return result
