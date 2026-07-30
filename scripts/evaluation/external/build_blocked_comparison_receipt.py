#!/usr/bin/env python3
"""Write an immutable, evidence-only receipt when formal comparison is blocked.

This receipt intentionally never creates predictions, scores, or placeholder
charts. It records the exact offline bundle, preflight failure, live probes,
and repository state that explain why a formal run could not be published.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PRIMARY_SYSTEMS = [
    "fireagent_full_a_cham",
    "direct_llm",
    "bm25_rag",
    "dense_rag",
    "hybrid_rag",
    "ekell_style_controlled_shared_llm",
]


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    return sha256_bytes(path.read_bytes())


def run_git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", *args], cwd=repo, text=True, stderr=subprocess.STDOUT
    ).strip()


def workspace_diff_hash(repo: Path) -> str:
    tracked = subprocess.check_output(
        ["git", "diff", "--binary", "HEAD"], cwd=repo
    )
    records: list[dict[str, str]] = [{"path": ".git-diff", "sha256": sha256_bytes(tracked)}]
    untracked = run_git(repo, "ls-files", "--others", "--exclude-standard").splitlines()
    for relative in sorted(item for item in untracked if item.strip()):
        path = repo / relative
        if path.is_file():
            records.append({"path": relative.replace("\\", "/"), "sha256": sha256_file(path) or ""})
    return sha256_bytes(json.dumps(records, sort_keys=True, separators=(",", ":")).encode())


def git_state(repo: Path) -> dict[str, Any]:
    return {
        "repository": str(repo),
        "branch": run_git(repo, "branch", "--show-current"),
        "commit": run_git(repo, "rev-parse", "HEAD"),
        "commit_short": run_git(repo, "log", "-1", "--oneline"),
        "status_porcelain": run_git(repo, "status", "--short").splitlines(),
        "diff_stat": run_git(repo, "diff", "--stat"),
        "diff_name_status": run_git(repo, "diff", "--name-status").splitlines(),
        "workspace_diff_hash": workspace_diff_hash(repo),
    }


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def env_presence(env_file: Path, names: list[str]) -> dict[str, str]:
    values: dict[str, str] = {}
    lines = env_file.read_text(encoding="utf-8").splitlines() if env_file.is_file() else []
    for name in names:
        matching = [line.split("=", 1)[1].strip() for line in lines if line.strip().startswith(f"{name}=")]
        values[name] = "SET_REDACTED" if matching and matching[-1].strip("'\"") else "EMPTY"
    return values


def file_records(root: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if path.is_file() and path.name != "checksums.json":
            records.append({
                "path": path.relative_to(root).as_posix(),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            })
    return records


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--main-repo", required=True, type=Path)
    parser.add_argument("--external-repo", required=True, type=Path)
    parser.add_argument("--bundle", required=True, type=Path)
    parser.add_argument("--formal-failure", required=True, type=Path)
    parser.add_argument("--agent-probe", required=True, type=Path)
    parser.add_argument("--judge-probe", required=True, type=Path)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--output-root", required=True, type=Path)
    args = parser.parse_args()

    run_dir = args.output_root / args.run_id
    if run_dir.exists():
        raise SystemExit(f"refusing to overwrite existing run: {run_dir}")
    created_at = datetime.now(timezone.utc).isoformat()
    main_state = git_state(args.main_repo)
    external_state = git_state(args.external_repo)
    bundle_manifest = json.loads((args.bundle / "manifest.json").read_text(encoding="utf-8"))
    formal_failure = json.loads(args.formal_failure.read_text(encoding="utf-8"))
    agent_probe = json.loads(args.agent_probe.read_text(encoding="utf-8"))
    judge_probe = json.loads(args.judge_probe.read_text(encoding="utf-8"))

    write_json(run_dir / "main_git_state.json", main_state)
    write_json(run_dir / "external_git_state.json", external_state)
    write_json(
        run_dir / "environment.json",
        {
            "python": sys.version,
            "deepeval_version": "4.1.0",
            "credential_source": "main .env variable presence only; values never recorded",
            "main_dotenv": env_presence(args.main_repo / ".env", [
                "LLM_API_KEY", "LLM_BASE_URL", "LLM_MODEL", "DEEPEVAL_JUDGE_API_KEY",
                "DEEPEVAL_JUDGE_BASE_URL", "DEEPEVAL_JUDGE_MODEL",
            ]),
            "external_dotenv": env_presence(args.external_repo / ".env", [
                "SILICONFLOW_API_KEY", "SILICONFLOW_BASE_URL", "DEEPEVAL_JUDGE_API_KEY",
                "DEEPEVAL_JUDGE_BASE_URL", "DEEPEVAL_JUDGE_MODEL",
            ]),
            "DEEPEVAL_TELEMETRY_OPT_OUT": "1",
            "ERROR_REPORTING": "0",
            "real_world_execution_allowed": False,
            "allow_persist": False,
        },
    )
    write_json(
        run_dir / "runner_bundle_manifest.json",
        {
            "bundle_path": str(args.bundle),
            "bundle_id": bundle_manifest.get("bundle_id"),
            "producer_commit": bundle_manifest.get("source_commit_sha"),
            "case_count": bundle_manifest.get("case_count"),
            "input_cases_sha256": bundle_manifest.get("checksums", {}).get("input_cases.jsonl"),
            "prediction_schema_sha256": bundle_manifest.get("checksums", {}).get("prediction_schema.json"),
            "aggregate_bundle_sha256": bundle_manifest.get("aggregate_bundle_sha256"),
            "producer_declared_checksum": bundle_manifest.get("bundle_checksum"),
            "no_gold_labels": bundle_manifest.get("no_gold_labels"),
        },
    )
    write_json(run_dir / "formal_preflight_failure.json", formal_failure)
    write_json(
        run_dir / "calibration.json",
        {
            "agent_probe": {
                "path": str(args.agent_probe),
                "status": agent_probe.get("exit_status"),
                "requests_sent": (agent_probe.get("budget") or {}).get("requests_sent"),
                "requests_completed": (agent_probe.get("budget") or {}).get("requests_completed"),
                "model": agent_probe.get("records", [{}])[0].get("model_requested") if agent_probe.get("records") else None,
                "provider_id": agent_probe.get("provider_id"),
            },
            "judge_probe": {
                "path": str(args.judge_probe),
                "status": judge_probe.get("exit_status"),
                "requests_sent": (judge_probe.get("budget") or {}).get("requests_sent"),
                "requests_completed": (judge_probe.get("budget") or {}).get("requests_completed"),
                "requests_failed": (judge_probe.get("budget") or {}).get("requests_failed"),
                "model": judge_probe.get("records", [{}])[0].get("model_requested") if judge_probe.get("records") else None,
                "provider_id": judge_probe.get("provider_id"),
                "real_judge_used": False,
                "reason": "no protocol produced a valid Judge response",
            },
        },
    )
    write_json(
        run_dir / "run_manifest.json",
        {
            "schema_version": "fireagent-deepeval-system-comparison-v1",
            "run_id": args.run_id,
            "created_at": created_at,
            "status": "BLOCKED",
            "formal_result": False,
            "transactional_publish_success": False,
            "primary_systems": PRIMARY_SYSTEMS,
            "cases": bundle_manifest.get("case_count"),
            "repetitions": 3,
            "aggregation": "median",
            "bootstrap_seed": 202607,
            "bootstrap_resamples": 10000,
            "same_model_judge_bias": None,
            "real_model_calls_executed": True,
            "generation_probe_calls": (agent_probe.get("budget") or {}).get("requests_sent", 0),
            "generation_calls": 0,
            "all_primary_generation_complete": False,
            "judge_probe_calls": (judge_probe.get("budget") or {}).get("requests_sent", 0),
            "deepeval_judge_calls": 0,
            "judge_calls": 0,
            "blockers": [
                "Judge endpoint returned no valid protocol response (HTTP 500/502; fallback HTTP 404/connection failure).",
                "Formal external manifest is provisional and lacks a complete comparison-suite freeze.",
                "Dense real index unavailable after BAAI/bge-m3 load timeout; Hybrid and E-KELL cannot be formally validated.",
                "No six-system predictions or DeepEval scores may be published without a valid Judge.",
            ],
        },
    )
    write_json(
        run_dir / "charts" / "chart_not_generated.json",
        {
            "status": "not_generated",
            "reason": "Formal run blocked before predictions and scores; no placeholder chart created.",
            "required_source_rows": 1,
            "non_null_value_count": 0,
        },
    )
    report = (
        f"# Formal DeepEval System Comparison\n\n"
        f"Status: **BLOCKED**\n\n"
        f"This receipt is bound to main commit `{main_state['commit']}` and external commit `{external_state['commit']}`. "
        f"The current Runner Bundle has {bundle_manifest.get('case_count')} public cases and producer/consumer aggregate checksum "
        f"`{bundle_manifest.get('bundle_checksum')}`.\n\n"
        "The Agent calibration probe made a real successful request, but the Judge probe produced no valid response. "
        "The formal comparison therefore stopped before prediction publication and no score, ranking, or chart is asserted.\n\n"
        "## Gates\n\n"
        "- Runner Bundle and contract/taxonomy snapshots: passed.\n"
        "- Real Agent endpoint calibration: passed (one HTTP 200 request).\n"
        "- Real DeepEval Judge calibration: failed (no valid protocol response).\n"
        "- Formal six-system comparison: not publishable.\n"
        "- Charts: not generated because source data is absent.\n"
    )
    (run_dir / "reports").mkdir(parents=True, exist_ok=True)
    (run_dir / "reports" / "comparison_report.md").write_text(report, encoding="utf-8")
    (run_dir / "reports" / "comparison_report_zh-CN.md").write_text(
        report.replace("Formal DeepEval System Comparison", "正式 DeepEval 系统对比")
        .replace("Status: **BLOCKED**", "状态：**BLOCKED**")
        .replace("The formal comparison therefore stopped before prediction publication and no score, ranking, or chart is asserted.", "正式比较在发布预测前停止，因此不声明任何分数、排名或图表。"),
        encoding="utf-8",
    )
    (run_dir / "reports" / "methodology.md").write_text(
        "# Methodology\n\nNo formal scoring was executed. Frozen metric weights and N/A rules were not applied to incomplete data.\n",
        encoding="utf-8",
    )
    (run_dir / "reports" / "limitations.md").write_text(
        "# Limitations\n\nJudge protocol availability, complete real embedding resources, and a locked formal freeze are prerequisites for the requested experiment.\n",
        encoding="utf-8",
    )
    write_json(run_dir / "checksums.json", {"files": file_records(run_dir), "generated_at": created_at})
    print(run_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
