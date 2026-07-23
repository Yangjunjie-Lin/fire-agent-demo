"""Canonical DAP-Bench runner that writes predictions only."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
import platform
import subprocess
from typing import Any, Iterable

from ..baselines import get_method
from ..contracts import DAPBenchInstance, DAPBenchPrediction, stable_hash
from ..dataset import BENCHMARK_VERSION


@dataclass(frozen=True, slots=True)
class BenchmarkRunConfig:
    config_id: str
    seed: int = 10_031
    timeout_seconds: float = 30.0
    max_instances: int | None = None
    include_hidden: bool = False
    parallelism: int = 1
    real_world_execution_allowed: bool = False
    allow_persist: bool = False
    paid_api_allowed: bool = False

    def __post_init__(self) -> None:
        if self.real_world_execution_allowed or self.allow_persist or self.paid_api_allowed:
            raise ValueError("DAP-Bench runs must remain offline, non-persistent, and no-paid-API")
        if self.timeout_seconds <= 0 or self.parallelism <= 0:
            raise ValueError("timeout and parallelism must be positive")
        if self.max_instances is not None and self.max_instances <= 0:
            raise ValueError("max_instances must be positive")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _git(command: list[str]) -> str:
    try:
        return subprocess.run(command, check=False, capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return "unavailable"


class DAPBenchRunner:
    """Run one method on public projections; no evaluator imports are allowed."""

    runner_version = "dap-runner-1.0.0"

    def __init__(self, *, instances: Iterable[DAPBenchInstance], output_root: str | Path = "artifacts/dap_bench/runs") -> None:
        self._instances = tuple(instances)
        self.output_root = Path(output_root)

    def run(self, *, method_id: str, split_id: str, config: BenchmarkRunConfig) -> dict[str, Any]:
        method = get_method(method_id)
        if split_id == "all_non_hidden":
            selected = [item for item in self._instances if item.split != "hidden_final_test"]
        elif split_id == "formal":
            selected = [item for item in self._instances if item.source_layer == "FORMAL_GENERATOR" and (config.include_hidden or item.split != "hidden_final_test")]
        elif split_id == "simulation":
            selected = [item for item in self._instances if item.source_layer == "SIMULATION" and (config.include_hidden or item.split != "hidden_final_test")]
        elif split_id == "curated":
            selected = [item for item in self._instances if item.source_layer == "EXPERT_CURATED" and (config.include_hidden or item.split != "hidden_final_test")]
        else:
            selected = [item for item in self._instances if item.split == split_id]
        if not config.include_hidden:
            selected = [item for item in selected if item.split != "hidden_final_test"]
        selected.sort(key=lambda item: item.instance_id)
        if config.max_instances is not None:
            selected = selected[: config.max_instances]
        config_hash = stable_hash(config.to_dict())
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        safe_method = "".join(char.lower() if char.isalnum() else "-" for char in method_id).strip("-")
        run_id = f"{timestamp}-{safe_method}-{split_id}"
        run_dir = self.output_root / run_id
        counter = 1
        while run_dir.exists():
            run_dir = self.output_root / f"{run_id}-{counter}"
            counter += 1
        run_dir.mkdir(parents=True, exist_ok=False)
        predictions_path = run_dir / "predictions.jsonl"
        errors_path = run_dir / "errors.jsonl"
        predictions: list[DAPBenchPrediction] = []
        errors: list[dict[str, Any]] = []
        with predictions_path.open("w", encoding="utf-8", newline="\n") as prediction_file:
            for instance in selected:
                public = instance.method_view()
                if any(key.startswith("gold_") or key == "gold_layers" for key in public):
                    raise RuntimeError("gold field crossed runner boundary")
                try:
                    prediction = method.predict(public)
                except Exception as exc:
                    prediction = DAPBenchPrediction(
                        instance_id=instance.instance_id,
                        method_id=method_id,
                        mode="BLOCK",
                        repair_status="INFEASIBLE",
                        release_verdict=False,
                        fallback=True,
                        error=f"{type(exc).__name__}: {exc}",
                    )
                    errors.append({"instance_id": instance.instance_id, "error_type": "MODEL_FAILURE", "message": str(exc)})
                predictions.append(prediction)
                prediction_file.write(json.dumps(prediction.to_dict(), ensure_ascii=False, sort_keys=True) + "\n")
        with errors_path.open("w", encoding="utf-8", newline="\n") as error_file:
            for error in errors:
                error_file.write(json.dumps(error, ensure_ascii=False, sort_keys=True) + "\n")
        manifest = {
            "run_id": run_dir.name,
            "method_id": method_id,
            "method_version": "1.0.0",
            "benchmark_version": BENCHMARK_VERSION,
            "runner_version": self.runner_version,
            "split_id": split_id,
            "config": config.to_dict(),
            "config_hash": config_hash,
            "seed_manifest": {"run_seed": config.seed},
            "environment": {"python": platform.python_version(), "platform": platform.platform(), "network_used": False, "paid_api_used": False},
            "git_commit": _git(["git", "rev-parse", "HEAD"]),
            "workspace_status": _git(["git", "status", "--porcelain"]),
            "dependency_versions": {"python": platform.python_version()},
            "instance_count": len(selected),
            "error_count": len(errors),
            "timeout_count": 0,
            "latency_ms": sum(item.latency_ms for item in predictions),
            "tokens": sum(item.tokens for item in predictions),
            "tool_calls": sum(item.tool_calls for item in predictions),
            "solver_calls": sum(item.solver_calls for item in predictions),
            "fallbacks": sum(item.fallback for item in predictions),
            "prediction_checksum": stable_hash([item.to_dict() for item in predictions]),
            "created_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "real_world_execution_allowed": False,
            "allow_persist": False,
            "gold_access": False,
        }
        (run_dir / "run_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (run_dir / "environment.json").write_text(json.dumps(manifest["environment"], ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (run_dir / "checksums.json").write_text(json.dumps({"predictions.jsonl": stable_hash(predictions_path.read_bytes()), "errors.jsonl": stable_hash(errors_path.read_bytes())}, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        return {**manifest, "run_dir": str(run_dir), "predictions_path": str(predictions_path), "errors_path": str(errors_path)}


__all__ = ["BenchmarkRunConfig", "DAPBenchRunner"]
