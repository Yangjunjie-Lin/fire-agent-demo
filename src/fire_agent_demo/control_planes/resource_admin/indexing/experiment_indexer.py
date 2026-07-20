from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_admin.models import Asset, QualityIssue
from fire_agent_demo.control_planes.resource_admin.indexing.asset_indexer import stable_issue_id


def _first(payload: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if payload.get(key) not in (None, ""):
            return payload[key]
    return None


def _valid_sha(value: Any) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{64}", str(value or "")))


class ExperimentIndexer:
    def __init__(self, repo_root: Path): self.repo_root = repo_root

    def index(self, roots: Iterable[Path], known_bundles: dict[str, str | None]) -> tuple[list[Asset], list[dict[str, Any]], list[dict[str, Any]], list[QualityIssue]]:
        assets: dict[str, Asset] = {}
        experiments: list[dict[str, Any]] = []
        hints: list[dict[str, Any]] = []
        issues: list[QualityIssue] = []
        manifest_paths: set[Path] = set()
        for root in roots:
            root = Path(root).resolve()
            if root.is_file() and root.suffix == ".json": manifest_paths.add(root)
            elif root.is_dir():
                manifest_paths.update(path for path in root.rglob("*.json") if "manifest" in path.name.lower() or "experiment" in path.name.lower())
                if "resource_experiments" in root.as_posix():
                    for directory in sorted((item for item in root.rglob("*") if item.is_dir()), key=lambda item: item.as_posix()):
                        direct_files = [item for item in directory.iterdir() if item.is_file()]
                        if direct_files and not any("manifest" in item.name.lower() and item.suffix == ".json" for item in direct_files):
                            key = self._relative(directory)
                            issues.append(QualityIssue(stable_issue_id("experiment_missing_manifest", None, key), "experiment_missing_manifest", "medium", None, f"experiment-like output directory has no manifest: {key}", details={"output_path": key}))
        for path in sorted(manifest_paths, key=lambda item: item.as_posix()):
            try: payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError): continue
            if not isinstance(payload, dict): continue
            run_id = _first(payload, "run_id", "experiment_run_id")
            if not run_id:
                continue
            run_id = str(run_id)
            bundle_id = _first(payload, "bundle_id", "resource_bundle_id", "effective_resource_bundle_id")
            bundle_sha = _first(payload, "resource_bundle_sha256", "effective_resource_bundle_sha256")
            runtime_sha = _first(payload, "runtime_config_sha256", "runtime_sha256")
            dataset_sha = _first(payload, "dataset_sha256", "case_set_sha256")
            execution_class = self._execution_class(payload)
            record = {"run_id": run_id, "execution_class": execution_class, "status": _first(payload, "status", "run_status", "experiment_status"), "bundle_id": str(bundle_id) if bundle_id else None, "resource_bundle_sha256": str(bundle_sha) if bundle_sha else None, "runtime_config_sha256": str(runtime_sha) if runtime_sha else None, "dataset_sha256": str(dataset_sha) if dataset_sha else None, "method_id": _first(payload, "method_id", "method"), "output_path": self._relative(path.parent), "manifest": payload}
            experiments.append(record)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            assets[run_id] = Asset(run_id, "experiment_run", title=run_id, review_status=str(record["status"] or "unknown"), source_path=self._relative(path), sha256=digest, content_fingerprint=digest, formal_eligible=execution_class == "formal" and bool(payload.get("experiment_formal_eligible", payload.get("formal_eligible", False))), metadata={**payload, "execution_class": execution_class})
            if bundle_id:
                if str(bundle_id) in known_bundles:
                    hints.append({"source": run_id, "type": "USES_BUNDLE", "target": str(bundle_id), "provenance": {"field": "bundle_id", "path": self._relative(path)}})
                else:
                    issues.append(QualityIssue(stable_issue_id("experiment_unknown_bundle_id", run_id, str(bundle_id)), "experiment_unknown_bundle_id", "medium", run_id, f"experiment references unknown bundle ID {bundle_id}"))
            if bundle_sha:
                known_shas = {str(value) for value in known_bundles.values() if value}
                if str(bundle_sha) not in known_shas:
                    issues.append(QualityIssue(stable_issue_id("experiment_unknown_bundle_sha", run_id, str(bundle_sha)), "experiment_unknown_bundle_sha", "medium", run_id, f"experiment references unknown or historical bundle SHA {bundle_sha}"))
            for value, asset_type, relation_type, prefix in ((runtime_sha, "runtime_config", "USES_RUNTIME", "runtime"), (dataset_sha, "dataset", "USES_DATASET", "dataset")):
                if value:
                    asset_id = f"{prefix}:{value}"
                    assets.setdefault(asset_id, Asset(asset_id, asset_type, title=str(value), sha256=str(value) if _valid_sha(value) else None, content_fingerprint=str(value), metadata={"declared_sha256": value, "sha256_valid": _valid_sha(value)}))
                    if not _valid_sha(value):
                        issue_type = f"experiment_invalid_{prefix}_sha"
                        issues.append(QualityIssue(stable_issue_id(issue_type, run_id, str(value)), issue_type, "high", run_id, f"experiment {prefix} SHA is not a lowercase 64-character SHA-256"))
                    hints.append({"source": run_id, "type": relation_type, "target": asset_id, "provenance": {"manifest": self._relative(path)}})
            report_value = _first(payload, "report_path", "evaluation_report_path")
            if report_value:
                report_id = "report:" + hashlib.sha256(str(report_value).encode("utf-8")).hexdigest()[:24]
                assets.setdefault(report_id, Asset(report_id, "evaluation_report", title=str(report_value), source_path=str(report_value), content_fingerprint=report_id.split(":", 1)[1], metadata={"path": report_value}))
                hints.append({"source": run_id, "type": "PRODUCES_REPORT", "target": report_id, "provenance": {"field": "report_path", "manifest": self._relative(path)}})
        return sorted(assets.values(), key=lambda item: item.asset_id), sorted(experiments, key=lambda item: item["run_id"]), hints, issues

    def _relative(self, path: Path) -> str:
        try: return path.relative_to(self.repo_root).as_posix()
        except ValueError: return path.as_posix()

    @staticmethod
    def _execution_class(payload: dict[str, Any]) -> str:
        explicit = str(payload.get("execution_class") or "").strip().lower()
        if explicit in {"formal", "development"}:
            return explicit
        for key in ("formal_mode", "experiment_formal_eligible", "formal_eligible"):
            value = payload.get(key)
            if value is True:
                return "formal"
            if value is False:
                return "development"
        return "unknown"
