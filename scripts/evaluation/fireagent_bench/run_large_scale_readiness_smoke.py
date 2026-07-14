#!/usr/bin/env python3
"""Run offline large-scale readiness smokes A-H."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import yaml


REPO_ROOT = Path(__file__).resolve().parents[3]
SRC_DIR = REPO_ROOT / "src"
for path in (REPO_ROOT, SRC_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from fire_agent_demo.evaluation.resource_experiments.runner import (  # noqa: E402
    apply_resource_ablation,
    compute_effective_resource_fingerprint,
)
from fire_agent_demo.resources import load_resource_bundle  # noqa: E402

DEFAULT_CONFIG = REPO_ROOT / "configs" / "experiments" / "resource_benchmark_v1.yaml"
FORMAL_EXAMPLE_CONFIG = (
    REPO_ROOT / "configs" / "experiments" / "resource_benchmark_formal_v1.example.yaml"
)
CRITICAL_SMOKES = {"A", "B", "C", "D", "G"}


def _json_default(value: Any) -> str:
    return str(value)


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=_json_default) + "\n",
        encoding="utf-8",
    )


def _sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _mtime(path: Path) -> float | None:
    return path.stat().st_mtime if path.is_file() else None


def _run(
    command: list[str],
    *,
    cwd: Path = REPO_ROOT,
    timeout: int = 180,
) -> dict[str, Any]:
    completed = subprocess.run(
        command,
        cwd=cwd,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    return {
        "command": command,
        "returncode": completed.returncode,
        "stdout": completed.stdout[-4000:],
        "stderr": completed.stderr[-4000:],
    }


def _load_yaml(path: Path) -> dict[str, Any]:
    loaded = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"expected YAML mapping: {path}")
    return loaded


def _write_experiment_config(
    path: Path,
    *,
    base_config: Path = DEFAULT_CONFIG,
    experiment_id: str,
    output_root: Path,
    warmup_cases: int,
    repetitions: int,
    workers: int,
    resume: bool = True,
) -> Path:
    payload = copy.deepcopy(_load_yaml(base_config))
    payload["experiment_id"] = experiment_id
    payload["formal_mode"] = bool(payload.get("formal_mode", False))
    payload.setdefault("execution", {})
    payload["execution"]["input_llm_mode"] = "off"
    payload["execution"]["agent_llm_mode"] = "off"
    payload["execution"]["workers"] = int(workers)
    payload["execution"]["warmup_cases"] = int(warmup_cases)
    payload["execution"]["repetitions"] = int(repetitions)
    payload["execution"]["resume"] = bool(resume)
    payload.setdefault("output", {})
    payload["output"]["root"] = str(output_root).replace("\\", "/")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(payload, sort_keys=False), encoding="utf-8")
    return path


def _run_dir(output_root: Path, experiment_id: str, run_id: str) -> Path:
    return output_root / experiment_id / run_id


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _smoke_result(name: str, critical: bool, fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    started = datetime.now(timezone.utc).isoformat()
    try:
        payload = fn()
        passed = bool(payload.pop("passed"))
        return {
            "smoke": name,
            "critical": critical,
            "passed": passed,
            "started_at_utc": started,
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "smoke": name,
            "critical": critical,
            "passed": False,
            "started_at_utc": started,
            "completed_at_utc": datetime.now(timezone.utc).isoformat(),
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }


def smoke_a(run_root: Path) -> dict[str, Any]:
    output = run_root / "A_single_scenario.json"
    result = _run(
        [
            sys.executable,
            "scripts/run_scenario.py",
            "--scenario",
            "Smoke reported near a server room; recommend safe next checks only.",
            "--scenario-id",
            "readiness_smoke_A",
            "--input-llm-mode",
            "off",
            "--agent-llm-mode",
            "off",
            "--output",
            str(output),
            "--pretty",
        ],
        timeout=120,
    )
    return {"passed": result["returncode"] == 0 and output.is_file(), "subprocess": result}


def _dynamic_state_path(run_root: Path) -> Path:
    existing = REPO_ROOT / "data" / "examples" / "dynamic_state.json"
    if existing.is_file():
        return existing
    generated = run_root / "B_dynamic_state.json"
    _write_json(
        generated,
        {
            "schema_version": "fireagent-dynamic-state-v1",
            "timestamp": "2026-07-09T10:00:00+08:00",
            "source": "readiness_smoke",
            "is_realtime": False,
            "sensors": {
                "smoke_level": {
                    "value": "medium",
                    "confidence": 0.8,
                    "is_stale": False,
                }
            },
            "equipment": {},
            "routes": {},
            "resources": {},
            "occupancy": {},
        },
    )
    return generated


def smoke_b(run_root: Path) -> dict[str, Any]:
    output = run_root / "B_4c_scenario.json"
    dynamic_state = _dynamic_state_path(run_root)
    result = _run(
        [
            sys.executable,
            "scripts/run_scenario.py",
            "--scenario",
            "A fire alarm is active and a 4C snapshot is available.",
            "--scenario-id",
            "readiness_smoke_B",
            "--input-llm-mode",
            "off",
            "--agent-llm-mode",
            "off",
            "--dynamic-state-json",
            str(dynamic_state),
            "--output",
            str(output),
            "--pretty",
        ],
        timeout=120,
    )
    return {
        "passed": result["returncode"] == 0 and output.is_file(),
        "dynamic_state": str(dynamic_state),
        "subprocess": result,
    }


def smoke_resource_run(
    run_root: Path,
    *,
    label: str,
    max_cases: int,
    warmup_cases: int,
    repetitions: int,
    workers: int,
    run_id: str,
) -> dict[str, Any]:
    output_root = run_root / "resource_outputs"
    experiment_id = f"readiness_smoke_{label}"
    config_path = run_root / "configs" / f"{experiment_id}.yaml"
    _write_experiment_config(
        config_path,
        experiment_id=experiment_id,
        output_root=output_root,
        warmup_cases=warmup_cases,
        repetitions=repetitions,
        workers=workers,
    )
    result = _run(
        [
            sys.executable,
            "scripts/evaluation/fireagent_bench/run_resource_experiment.py",
            "--config",
            str(config_path),
            "--max-cases",
            str(max_cases),
            "--workers",
            str(workers),
            "--run-id",
            run_id,
        ],
        timeout=240,
    )
    run_dir = _run_dir(output_root, experiment_id, run_id)
    manifest_path = run_dir / "experiment_manifest.json"
    manifest = _read_json(manifest_path) if manifest_path.is_file() else {}
    state = _read_json(run_dir / "run_state.json") if (run_dir / "run_state.json").is_file() else {}
    predictions_path = (
        run_dir / "predictions_by_execution.jsonl"
        if repetitions > 1
        else run_dir / "predictions.jsonl"
    )
    prediction_rows = (
        len([line for line in predictions_path.read_text(encoding="utf-8").splitlines() if line])
        if predictions_path.is_file()
        else 0
    )
    expected_formal = max_cases * repetitions
    passed = (
        result["returncode"] == 0
        and manifest.get("warmup_cases") == warmup_cases
        and manifest.get("formal_execution_count") == expected_formal
        and manifest.get("unique_case_count") == max_cases
        and prediction_rows == expected_formal
    )
    return {
        "passed": passed,
        "run_dir": str(run_dir),
        "manifest": manifest,
        "run_state": state,
        "prediction_rows": prediction_rows,
        "subprocess": result,
    }


def smoke_e(_run_root: Path) -> dict[str, Any]:
    base = load_resource_bundle(REPO_ROOT / "configs" / "resources" / "default_v1.yaml")
    no_4a, suppress_4a = apply_resource_ablation(base, ["rules"])
    no_4b, suppress_4b = apply_resource_ablation(base, ["4b"])
    fp_4a = compute_effective_resource_fingerprint(
        parent_bundle=base,
        filtered_bundle=no_4a,
        suppress_dynamic=suppress_4a,
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4a",
        disabled_resources=["rules"],
    )
    fp_4b = compute_effective_resource_fingerprint(
        parent_bundle=base,
        filtered_bundle=no_4b,
        suppress_dynamic=suppress_4b,
        experiment_type="resource_ablation",
        resource_ablation_id="resource_no_4b",
        disabled_resources=["4b"],
    )
    return {
        "passed": fp_4a.effective_resource_bundle_sha256
        != fp_4b.effective_resource_bundle_sha256,
        "no_4a_sha256": fp_4a.effective_resource_bundle_sha256,
        "no_4b_sha256": fp_4b.effective_resource_bundle_sha256,
    }


def smoke_f(run_root: Path) -> dict[str, Any]:
    first = smoke_resource_run(
        run_root,
        label="F_resume",
        max_cases=3,
        warmup_cases=1,
        repetitions=1,
        workers=1,
        run_id="resume_same_run",
    )
    output_root = run_root / "resource_outputs"
    experiment_id = "readiness_smoke_F_resume"
    config_path = run_root / "configs" / f"{experiment_id}.yaml"
    second = _run(
        [
            sys.executable,
            "scripts/evaluation/fireagent_bench/run_resource_experiment.py",
            "--config",
            str(config_path),
            "--max-cases",
            "3",
            "--workers",
            "1",
            "--run-id",
            "resume_same_run",
            "--resume",
        ],
        timeout=180,
    )
    run_dir = _run_dir(output_root, experiment_id, "resume_same_run")
    state = _read_json(run_dir / "run_state.json") if (run_dir / "run_state.json").is_file() else {}
    completed = len(state.get("completed_execution_ids") or [])
    return {
        "passed": bool(first.get("passed")) and second["returncode"] == 0 and completed >= 4,
        "first": first,
        "second_subprocess": second,
        "completed_execution_count": completed,
    }


def smoke_g(run_root: Path) -> dict[str, Any]:
    output_root = run_root / "formal_blocked_outputs"
    run_id = "formal_blocked"
    result = _run(
        [
            sys.executable,
            "scripts/evaluation/fireagent_bench/run_resource_experiment.py",
            "--config",
            str(FORMAL_EXAMPLE_CONFIG),
            "--max-cases",
            "2",
            "--output-root",
            str(output_root),
            "--run-id",
            run_id,
        ],
        timeout=180,
    )
    run_dir = _run_dir(output_root, "resource_benchmark_formal_v1", run_id)
    formal_gate_path = run_dir / "formal_gate.json"
    predictions = [run_dir / "predictions.jsonl", run_dir / "predictions_by_execution.jsonl"]
    prediction_rows = 0
    for path in predictions:
        if path.is_file():
            prediction_rows += len(
                [line for line in path.read_text(encoding="utf-8").splitlines() if line]
            )
    return {
        "passed": result["returncode"] != 0
        and formal_gate_path.is_file()
        and prediction_rows == 0,
        "run_dir": str(run_dir),
        "formal_gate_exists": formal_gate_path.is_file(),
        "prediction_rows": prediction_rows,
        "subprocess": result,
    }


def smoke_h(_run_root: Path) -> dict[str, Any]:
    manifest = (
        REPO_ROOT
        / "artifacts"
        / "fireagent_bench_v1"
        / "paper"
        / "manifests"
        / "paper_artifact_manifest.json"
    )
    before_hash = _sha256(manifest)
    before_mtime = _mtime(manifest)
    result = _run(
        [
            sys.executable,
            "scripts/evaluation/fireagent_bench/reproduce_paper_artifacts.py",
            "--preflight-only",
        ],
        timeout=240,
    )
    after_hash = _sha256(manifest)
    after_mtime = _mtime(manifest)
    unchanged = before_hash == after_hash and before_mtime == after_mtime
    return {
        "passed": result["returncode"] == 0 and unchanged,
        "manifest_path": str(manifest),
        "manifest_existed": before_hash is not None,
        "manifest_hash_unchanged": before_hash == after_hash,
        "manifest_mtime_unchanged": before_mtime == after_mtime,
        "subprocess": result,
    }


def render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Large-Scale Readiness Smoke Report",
        "",
        f"- Run ID: `{report['run_id']}`",
        f"- Critical pass: `{report['critical_passed']}`",
        f"- Output root: `{report['output_root']}`",
        "",
        "## Smokes",
        "",
    ]
    for result in report["smokes"]:
        lines.append(
            f"- {result['smoke']}: passed=`{result['passed']}` "
            f"critical=`{result['critical']}`"
        )
        if result.get("error_message"):
            lines.append(f"  Error: `{result['error_type']}: {result['error_message']}`")
    lines.append("")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run_root = REPO_ROOT / "outputs" / "readiness_smoke" / run_id
    run_root.mkdir(parents=True, exist_ok=True)

    smokes = [
        _smoke_result("A", True, lambda: smoke_a(run_root)),
        _smoke_result("B", True, lambda: smoke_b(run_root)),
        _smoke_result(
            "C",
            True,
            lambda: smoke_resource_run(
                run_root,
                label="C_10_case",
                max_cases=10,
                warmup_cases=2,
                repetitions=1,
                workers=2,
                run_id="ten_case",
            ),
        ),
        _smoke_result(
            "D",
            True,
            lambda: smoke_resource_run(
                run_root,
                label="D_repetition",
                max_cases=5,
                warmup_cases=2,
                repetitions=2,
                workers=1,
                run_id="repetition",
            ),
        ),
        _smoke_result("E", False, lambda: smoke_e(run_root)),
        _smoke_result("F", False, lambda: smoke_f(run_root)),
        _smoke_result("G", True, lambda: smoke_g(run_root)),
        _smoke_result("H", False, lambda: smoke_h(run_root)),
    ]
    critical_passed = all(
        item["passed"] for item in smokes if item["smoke"] in CRITICAL_SMOKES
    )
    report = {
        "schema_version": "fireagent-large-scale-readiness-smoke-v1",
        "run_id": run_id,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "output_root": str(run_root),
        "critical_smokes": sorted(CRITICAL_SMOKES),
        "critical_passed": critical_passed,
        "smokes": smokes,
    }
    _write_json(run_root / "readiness_smoke_report.json", report)
    (run_root / "readiness_smoke_report.md").write_text(
        render_markdown(report),
        encoding="utf-8",
    )
    print(f"readiness_smoke_report={run_root / 'readiness_smoke_report.json'}")
    print(f"critical_passed={critical_passed}")
    return 0 if critical_passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
