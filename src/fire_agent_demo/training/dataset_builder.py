"""Build supervised fine-tuning datasets from adjudicated FireAgent-Bench cases.

Targets are always Gold labels / final_response serialization. Model predictions
are never used as training targets.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

DEFAULT_FORBIDDEN_SPLITS: tuple[str, ...] = (
    "test_public",
    "test_private",
    "challenge",
    "seed_curated",
)

_SYSTEM_PROMPT = (
    "You are FireAgent, a fire-safety decision-support assistant. "
    "Produce a safety-bounded briefing and structured labels. "
    "Never authorize real-world firefighting execution."
)

_TOKEN_RE = re.compile(r"[a-z0-9_]+", re.IGNORECASE)

_SYNTHETIC_MARKERS = (
    "synthetic",
    "template",
    "seed_curated",
)


@dataclass
class BuildResult:
    samples: list[dict[str, Any]] = field(default_factory=list)
    train_samples: list[dict[str, Any]] = field(default_factory=list)
    validation_samples: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)
    leakage_detected: bool = False
    blocked_sample_ids: list[str] = field(default_factory=list)
    training_data_ready: bool = False
    manifest: dict[str, Any] = field(default_factory=dict)
    quality_report: dict[str, Any] = field(default_factory=dict)
    deduplication_report: dict[str, Any] = field(default_factory=dict)
    output_dir: Path | None = None


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_number}: expected a JSON object")
            rows.append(row)
    return rows


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, default=str) + "\n",
        encoding="utf-8",
    )


def _write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(
        json.dumps(row, ensure_ascii=False, default=str) + "\n" for row in rows
    )
    path.write_text(text, encoding="utf-8")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def tokenize(text: str) -> set[str]:
    return {token.lower() for token in _TOKEN_RE.findall(text or "")}


def jaccard_similarity(left: str, right: str) -> float:
    a = tokenize(left)
    b = tokenize(right)
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def has_source_provenance(case: dict[str, Any]) -> bool:
    source_type = str(case.get("source_type") or "").strip()
    source_ref = str(case.get("source_ref") or "").strip()
    return bool(source_type) and bool(source_ref)


def is_synthetic_template(case: dict[str, Any]) -> bool:
    split = str(case.get("split") or "").lower()
    if split == "seed_curated":
        return True
    haystacks = [
        split,
        str(case.get("source_type") or "").lower(),
        str(case.get("source_ref") or "").lower(),
        str((case.get("annotation") or {}).get("label_source") or "").lower(),
    ]
    return any(marker in value for value in haystacks for marker in _SYNTHETIC_MARKERS)


def _case_text_fingerprint(case: dict[str, Any]) -> str:
    input_block = case.get("input") if isinstance(case.get("input"), dict) else {}
    scenario = str(input_block.get("scenario") or "")
    case_id = str(case.get("case_id") or "")
    source_ref = str(case.get("source_ref") or "")
    return f"{case_id}\n{source_ref}\n{scenario}"


def _structured_gold_labels(gold: dict[str, Any]) -> dict[str, Any]:
    """Serialize approved Gold fields only — never prediction payloads."""
    keys = (
        "risk_signals",
        "risk_level",
        "required_tools",
        "routing_decisions",
        "required_actions",
        "blocked_actions",
        "missing_confirmations",
        "evidence_topics",
        "hitl_required",
        "deferred_tools",
        "degraded_status",
        "dependency_status",
        "final_response",
    )
    return {key: gold[key] for key in keys if key in gold}


def serialize_assistant_target(case: dict[str, Any]) -> str:
    gold = case.get("gold") if isinstance(case.get("gold"), dict) else {}
    # Explicitly ignore any prediction / predictions fields on the case.
    payload = {
        "schema": "fireagent-sft-target-v1",
        "final_response": gold.get("final_response"),
        "structured_labels": _structured_gold_labels(gold),
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def serialize_user_content(case: dict[str, Any]) -> str:
    input_block = case.get("input") if isinstance(case.get("input"), dict) else {}
    context = case.get("context") if isinstance(case.get("context"), dict) else {}
    snapshots = case.get("dynamic_snapshots")
    payload = {
        "scenario": input_block.get("scenario"),
        "language": input_block.get("language"),
        "input_mode": input_block.get("input_mode"),
        "context": context,
        "dynamic_snapshots": snapshots if isinstance(snapshots, list) else [],
    }
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _split_explicitly_allowed(
    split: str,
    *,
    allowed_splits: set[str],
    forbidden_splits: set[str],
    safety: dict[str, Any],
    allow_synthetic_template: bool,
) -> bool:
    if split not in forbidden_splits:
        return True
    if split not in allowed_splits:
        return False
    if split in {"test_public", "test_private"} and not safety.get(
        "allow_test_split_training", False
    ):
        return False
    if split == "test_private" and not safety.get("allow_private_test_access", False):
        return False
    if split == "seed_curated" and not allow_synthetic_template:
        return False
    if split == "challenge":
        # Challenge remains blocked unless removed from forbidden_splits.
        return False
    return True


def _assign_training_split(
    case: dict[str, Any],
    *,
    allowed_splits: list[str],
    validation_ratio: float,
    seed: int,
) -> str | None:
    case_split = str(case.get("split") or "")
    if case_split in allowed_splits:
        return case_split
    # Source cases (e.g. dev) are remapped into configured train/validation partitions.
    partitions = [s for s in allowed_splits if s in {"train", "validation"}]
    if not partitions:
        return None
    if "validation" not in partitions or validation_ratio <= 0:
        return "train" if "train" in partitions else partitions[0]
    case_id = str(case.get("case_id") or "")
    digest = hashlib.sha256(f"{seed}:{case_id}".encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) / 0xFFFFFFFF
    if bucket < validation_ratio and "validation" in partitions:
        return "validation"
    return "train" if "train" in partitions else partitions[0]


def _default_forbidden_reference_paths(repo_root: Path) -> list[Path]:
    cases_dir = repo_root / "benchmarks" / "fireagent_bench_v1" / "cases"
    candidates = [
        cases_dir / "test_public.jsonl",
        cases_dir / "test_private.jsonl",
        cases_dir / "test_private.example.jsonl",
        cases_dir / "challenge.jsonl",
        cases_dir / "seed_curated.jsonl",
    ]
    return [path for path in candidates if path.is_file()]


def _load_forbidden_reference_cases(
    repo_root: Path,
    data_cfg: dict[str, Any],
) -> list[dict[str, Any]]:
    refs: list[Path] = []
    configured = data_cfg.get("forbidden_reference_cases") or []
    for item in configured:
        path = Path(item)
        if not path.is_absolute():
            path = repo_root / path
        if path.is_file():
            refs.append(path)
    if not refs:
        refs = _default_forbidden_reference_paths(repo_root)
    rows: list[dict[str, Any]] = []
    for path in refs:
        rows.extend(_read_jsonl(path))
    return rows


def _check_leakage(
    candidates: list[dict[str, Any]],
    forbidden_cases: list[dict[str, Any]],
    *,
    near_duplicate_threshold: float,
) -> tuple[bool, list[str], list[dict[str, Any]]]:
    forbidden_ids = {
        str(case.get("case_id"))
        for case in forbidden_cases
        if case.get("case_id")
    }
    forbidden_refs = {
        str(case.get("source_ref")).strip()
        for case in forbidden_cases
        if str(case.get("source_ref") or "").strip()
    }
    forbidden_fingerprints = [
        (str(case.get("case_id") or ""), _case_text_fingerprint(case))
        for case in forbidden_cases
    ]

    blocked: list[str] = []
    details: list[dict[str, Any]] = []
    for case in candidates:
        case_id = str(case.get("case_id") or "")
        source_ref = str(case.get("source_ref") or "").strip()
        reasons: list[str] = []
        if case_id in forbidden_ids:
            reasons.append("case_id_overlap_forbidden_split")
        if source_ref and source_ref in forbidden_refs:
            reasons.append("shared_source_document")
        fingerprint = _case_text_fingerprint(case)
        for forbidden_id, forbidden_fp in forbidden_fingerprints:
            score = jaccard_similarity(fingerprint, forbidden_fp)
            if score >= near_duplicate_threshold:
                reasons.append(
                    f"near_duplicate_vs_forbidden:{forbidden_id}:{score:.4f}"
                )
                break
        if reasons:
            blocked.append(case_id)
            details.append({"case_id": case_id, "reasons": reasons})
    return bool(blocked), blocked, details


def _deduplicate(
    cases: list[dict[str, Any]],
    *,
    near_duplicate_threshold: float,
    enabled: bool,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not enabled:
        return cases, {
            "deduplicate": False,
            "input_count": len(cases),
            "output_count": len(cases),
            "exact_duplicates_removed": [],
            "near_duplicates_removed": [],
        }

    kept: list[dict[str, Any]] = []
    exact_removed: list[dict[str, Any]] = []
    near_removed: list[dict[str, Any]] = []
    seen_hashes: dict[str, str] = {}
    kept_fingerprints: list[tuple[str, str]] = []

    for case in cases:
        case_id = str(case.get("case_id") or "")
        fingerprint = _case_text_fingerprint(case)
        digest = _sha256_text(fingerprint)
        if digest in seen_hashes:
            exact_removed.append(
                {"case_id": case_id, "duplicate_of": seen_hashes[digest]}
            )
            continue
        near_hit = None
        for other_id, other_fp in kept_fingerprints:
            score = jaccard_similarity(fingerprint, other_fp)
            if score >= near_duplicate_threshold:
                near_hit = {"case_id": case_id, "near_duplicate_of": other_id, "score": score}
                break
        if near_hit:
            near_removed.append(near_hit)
            continue
        seen_hashes[digest] = case_id
        kept_fingerprints.append((case_id, fingerprint))
        kept.append(case)

    return kept, {
        "deduplicate": True,
        "near_duplicate_threshold": near_duplicate_threshold,
        "input_count": len(cases),
        "output_count": len(kept),
        "exact_duplicates_removed": exact_removed,
        "near_duplicates_removed": near_removed,
    }


def _reject(
    rejected: list[dict[str, Any]],
    case: dict[str, Any],
    reason: str,
) -> None:
    rejected.append(
        {
            "case_id": case.get("case_id"),
            "split": case.get("split"),
            "reason": reason,
        }
    )


def build_sft_dataset(
    config: dict[str, Any],
    *,
    repo_root: Path | None = None,
    write_outputs: bool = True,
) -> BuildResult:
    """Build SFT chat samples from adjudicated cases with leakage gates."""
    root = repo_root or _repo_root()
    data_cfg = dict(config.get("data") or {})
    safety = dict(config.get("safety") or {})
    training_cfg = dict(config.get("training") or {})

    allowed_splits = [str(item) for item in (data_cfg.get("allowed_splits") or [])]
    forbidden_splits = {
        str(item)
        for item in (
            data_cfg.get("forbidden_splits")
            if data_cfg.get("forbidden_splits") is not None
            else DEFAULT_FORBIDDEN_SPLITS
        )
    }
    require_adjudicated = bool(data_cfg.get("require_adjudicated", True))
    require_source_provenance = bool(data_cfg.get("require_source_provenance", True))
    allow_synthetic_template = bool(data_cfg.get("allow_synthetic_template", False))
    deduplicate = bool(data_cfg.get("deduplicate", True))
    near_duplicate_threshold = float(data_cfg.get("near_duplicate_threshold", 0.85))
    validation_ratio = float(data_cfg.get("validation_ratio", 0.1))
    seed = int(training_cfg.get("seed", 0))

    source_paths = []
    for item in data_cfg.get("source_cases") or []:
        path = Path(item)
        if not path.is_absolute():
            path = root / path
        source_paths.append(path)

    rejected: list[dict[str, Any]] = []
    accepted: list[dict[str, Any]] = []

    for path in source_paths:
        if not path.is_file():
            raise FileNotFoundError(f"source_cases not found: {path}")
        for case in _read_jsonl(path):
            case_id = str(case.get("case_id") or "")
            split = str(case.get("split") or "")

            if not _split_explicitly_allowed(
                split,
                allowed_splits=set(allowed_splits),
                forbidden_splits=forbidden_splits,
                safety=safety,
                allow_synthetic_template=allow_synthetic_template,
            ):
                _reject(rejected, case, f"forbidden_split:{split}")
                continue

            annotation = case.get("annotation") if isinstance(case.get("annotation"), dict) else {}
            if require_adjudicated and not bool(annotation.get("adjudicated")):
                _reject(rejected, case, "not_adjudicated")
                continue

            if require_source_provenance and not has_source_provenance(case):
                _reject(rejected, case, "missing_source_provenance")
                continue

            if is_synthetic_template(case) and not allow_synthetic_template:
                _reject(rejected, case, "synthetic_template_not_allowed")
                continue

            gold = case.get("gold") if isinstance(case.get("gold"), dict) else None
            if not gold or "final_response" not in gold:
                _reject(rejected, case, "missing_gold_final_response")
                continue

            training_split = _assign_training_split(
                case,
                allowed_splits=allowed_splits,
                validation_ratio=validation_ratio,
                seed=seed,
            )
            if training_split is None:
                _reject(rejected, case, "no_allowed_training_split")
                continue

            accepted.append({**case, "_training_split": training_split})

    accepted, dedup_report = _deduplicate(
        accepted,
        near_duplicate_threshold=near_duplicate_threshold,
        enabled=deduplicate,
    )

    forbidden_cases = _load_forbidden_reference_cases(root, data_cfg)
    leakage_detected, blocked_ids, leakage_details = _check_leakage(
        accepted,
        forbidden_cases,
        near_duplicate_threshold=near_duplicate_threshold,
    )
    if leakage_detected:
        blocked_set = set(blocked_ids)
        for case in accepted:
            if str(case.get("case_id")) in blocked_set:
                _reject(rejected, case, "leakage_vs_forbidden_split")
        accepted = [
            case for case in accepted if str(case.get("case_id")) not in blocked_set
        ]

    samples: list[dict[str, Any]] = []
    for case in accepted:
        case_id = str(case.get("case_id") or "")
        annotation = case.get("annotation") if isinstance(case.get("annotation"), dict) else {}
        fingerprint = _case_text_fingerprint(case)
        # Predictions on the case object are intentionally ignored for targets.
        _ = case.get("prediction")
        _ = case.get("predictions")
        sample = {
            "sample_id": f"sft_{case_id}",
            "messages": [
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": serialize_user_content(case)},
                {"role": "assistant", "content": serialize_assistant_target(case)},
            ],
            "source_case_id": case_id,
            "source_document_sha256": _sha256_text(
                str(case.get("source_ref") or "") + "\n" + fingerprint
            ),
            "label_source": annotation.get("label_source"),
            "adjudicated": bool(annotation.get("adjudicated")),
            "training_split": case.get("_training_split"),
        }
        samples.append(sample)

    train_samples = [s for s in samples if s["training_split"] == "train"]
    validation_samples = [s for s in samples if s["training_split"] == "validation"]

    needs_validation = "validation" in allowed_splits and validation_ratio > 0
    training_data_ready = (
        not leakage_detected
        and len(train_samples) > 0
        and (len(validation_samples) > 0 or not needs_validation)
    )

    output_dir = Path(str(data_cfg.get("output_dir") or "data/training/unnamed"))
    if not output_dir.is_absolute():
        output_dir = root / output_dir

    source_checksums = {
        str(path.relative_to(root) if path.is_relative_to(root) else path): _sha256_file(path)
        for path in source_paths
    }

    manifest = {
        "schema_version": "fireagent-training-dataset-v1",
        "run_name": config.get("run_name"),
        "sample_count": len(samples),
        "train_count": len(train_samples),
        "validation_count": len(validation_samples),
        "rejected_count": len(rejected),
        "source_cases": [str(p) for p in source_paths],
        "source_checksums": source_checksums,
        "require_adjudicated": require_adjudicated,
        "require_source_provenance": require_source_provenance,
        "forbidden_splits": sorted(forbidden_splits),
        "allowed_splits": allowed_splits,
        "training_data_ready": training_data_ready,
        "leakage_detected": leakage_detected,
    }

    quality_report = {
        "training_data_ready": training_data_ready,
        "leakage_detected": leakage_detected,
        "blocked_sample_ids": blocked_ids,
        "leakage_details": leakage_details,
        "rejected": rejected,
        "accepted_count": len(samples),
        "train_count": len(train_samples),
        "validation_count": len(validation_samples),
        "adjudicated_required": require_adjudicated,
        "source_provenance_required": require_source_provenance,
        "targets_from_predictions": False,
        "notes": (
            "Assistant targets are serialized from Gold final_response and structured "
            "labels only. Case prediction fields are ignored."
        ),
    }

    if write_outputs:
        output_dir.mkdir(parents=True, exist_ok=True)
        _write_jsonl(output_dir / "train.jsonl", train_samples)
        _write_jsonl(output_dir / "validation.jsonl", validation_samples)
        _write_json(output_dir / "dataset_manifest.json", manifest)
        _write_json(output_dir / "data_quality_report.json", quality_report)
        _write_json(output_dir / "deduplication_report.json", dedup_report)

    return BuildResult(
        samples=samples,
        train_samples=train_samples,
        validation_samples=validation_samples,
        rejected=rejected,
        leakage_detected=leakage_detected,
        blocked_sample_ids=blocked_ids,
        training_data_ready=training_data_ready,
        manifest=manifest,
        quality_report=quality_report,
        deduplication_report=dedup_report,
        output_dir=output_dir,
    )
