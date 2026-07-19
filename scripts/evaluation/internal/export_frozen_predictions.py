#!/usr/bin/env python3
"""Build a FrozenPredictionBundle from internal prediction artifacts."""

from __future__ import annotations

import sys
from pathlib import Path as _Path

_REPO_ROOT = _Path(__file__).resolve().parents[3]
_SRC_ROOT = _REPO_ROOT / "src"
for _candidate in (_REPO_ROOT, _SRC_ROOT):
    _text = str(_candidate)
    if _text not in sys.path:
        sys.path.insert(0, _text)

import argparse
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping

from scripts.evaluation.internal._bootstrap import REPO_ROOT, SRC_ROOT  # noqa: F401
from scripts.evaluation.internal._isolation import refuse_forbidden_imports
from scripts.evaluation.internal._subprocess import write_json

from fire_agent_demo.shared.evaluation_contracts import (
    PRODUCER_SUITE_INTERNAL,
    SCHEMA_VERSION,
    FrozenPredictionBundle,
    FrozenPredictionRecord,
    sha256_file,
    sha256_json,
    write_bundle,
)


DEFAULT_OUTPUT = (
    REPO_ROOT / "outputs" / "evaluation" / "internal" / "predictions"
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _git(*args: str) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=REPO_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            payload = json.loads(line)
            if isinstance(payload, dict):
                rows.append(payload)
    return rows


def _zero_sha() -> str:
    return "0" * 64


def _git_sha_or_placeholder(value: str) -> str:
    text = (value or "").strip().lower()
    if len(text) == 40 and all(ch in "0123456789abcdef" for ch in text):
        return text
    return "0" * 40


def build_bundle_from_predictions(
    *,
    predictions_path: Path,
    cases_path: Path | None = None,
    capability_manifest: Path | None = None,
    bundle_id: str | None = None,
    agent_provider_id: str | None = None,
) -> FrozenPredictionBundle:
    rows = _read_jsonl(predictions_path)
    if not rows:
        raise ValueError("predictions file is empty")

    records: list[FrozenPredictionRecord] = []
    case_ids: list[str] = []
    models: list[str] = []
    variants: list[str] = []
    max_repetition = 1
    for row in rows:
        case_id = str(row.get("case_id") or "")
        model = str(row.get("model") or row.get("agent_model") or "")
        variant = str(row.get("variant") or row.get("agent_variant") or "")
        repetition = int(row.get("repetition") or 1)
        if not case_id or not model or not variant:
            raise ValueError("prediction rows require case_id, model, and variant")
        if case_id not in case_ids:
            case_ids.append(case_id)
        if model not in models:
            models.append(model)
        if variant not in variants:
            variants.append(variant)
        max_repetition = max(max_repetition, repetition)
        actual = row.get("actual_output")
        if actual is None:
            actual = row.get("output_text")
        external = row.get("external_prediction")
        records.append(
            FrozenPredictionRecord(
                case_id=case_id,
                model=model,
                variant=variant,
                repetition=repetition,
                actual_output=None if actual is None else str(actual),
                external_prediction=dict(external) if isinstance(external, Mapping) else None,
                real_world_execution_allowed=False,
                allow_persist=False,
                metadata={
                    key: value
                    for key, value in row.items()
                    if key
                    not in {
                        "case_id",
                        "model",
                        "variant",
                        "repetition",
                        "actual_output",
                        "output_text",
                        "external_prediction",
                        "real_world_execution_allowed",
                        "allow_persist",
                    }
                },
            )
        )

    predictions_payload = [item.to_dict() for item in records]
    head = _git_sha_or_placeholder(_git("rev-parse", "HEAD"))
    base = _git_sha_or_placeholder(
        _git("merge-base", "HEAD", "origin/develop") or _git("rev-parse", "HEAD~1")
    )
    cases_sha = sha256_file(cases_path) if cases_path and cases_path.is_file() else _zero_sha()
    capability_sha = (
        sha256_file(capability_manifest)
        if capability_manifest and capability_manifest.is_file()
        else _zero_sha()
    )
    provider = agent_provider_id or str(rows[0].get("agent_provider_id") or "") or None
    return FrozenPredictionBundle(
        schema_version=SCHEMA_VERSION,
        bundle_id=bundle_id or f"internal_frozen_{_utc_now().replace(':', '').replace('-', '')}",
        producer_suite=PRODUCER_SUITE_INTERNAL,
        producer_head_sha=head,
        producer_base_sha=base,
        dataset_sha256=cases_sha,
        resource_bundle_sha256=_zero_sha(),
        runtime_config_sha256=_zero_sha(),
        provider_catalog_sha256=_zero_sha(),
        capability_manifest_sha256=capability_sha,
        prompt_sha256=_zero_sha(),
        cases_sha256=cases_sha,
        predictions_sha256=sha256_json(predictions_payload),
        case_ids=tuple(case_ids),
        models=tuple(models),
        variants=tuple(variants),
        repetitions=max_repetition,
        created_at=_utc_now(),
        real_world_execution_allowed=False,
        allow_persist=False,
        predictions=tuple(records),
        agent_provider_id=provider,
        agent_model=models[0] if models else None,
        agent_variant=variants[0] if variants else None,
    )


def export_frozen_predictions(
    *,
    predictions: str | Path,
    output: str | Path | None = None,
    cases: str | Path | None = None,
    capabilities: str | Path | None = None,
    bundle_id: str | None = None,
) -> Path:
    refuse_forbidden_imports()
    predictions_path = Path(predictions)
    out_dir = Path(output) if output else DEFAULT_OUTPUT
    out_dir.mkdir(parents=True, exist_ok=True)
    bundle = build_bundle_from_predictions(
        predictions_path=predictions_path,
        cases_path=Path(cases) if cases else None,
        capability_manifest=Path(capabilities) if capabilities else None,
        bundle_id=bundle_id,
    )
    target = out_dir / f"{bundle.bundle_id}.json"
    write_bundle(target, bundle)
    write_json(
        out_dir / f"{bundle.bundle_id}.export_manifest.json",
        {
            "schema_version": "internal-frozen-export-manifest-v1",
            "bundle_path": target.as_posix(),
            "predictions_path": predictions_path.as_posix(),
            "predictions_sha256": bundle.predictions_sha256,
            "created_at": bundle.created_at,
        },
    )
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", required=True)
    parser.add_argument("--cases")
    parser.add_argument("--capabilities")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--bundle-id")
    args = parser.parse_args(argv)
    path = export_frozen_predictions(
        predictions=args.predictions,
        output=args.output,
        cases=args.cases,
        capabilities=args.capabilities,
        bundle_id=args.bundle_id,
    )
    print(path.as_posix())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
