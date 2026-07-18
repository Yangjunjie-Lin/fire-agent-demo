from __future__ import annotations

import hashlib
import json
from pathlib import Path

from _common import BASE_SHA, OUTPUT_ROOT, ROOT, write_json


def _load(name: str) -> dict:
    return json.loads((OUTPUT_ROOT / name).read_text(encoding="utf-8"))


def _tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def _file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    benchmark = _load("benchmark_results.json")
    attacks = _load("attack_results.json")
    metamorphic = _load("metamorphic_results.json")
    ablations = _load("ablation_results.json")
    baseline = _load("baseline_comparison.json")
    passed = bool(
        benchmark["output_assurance_development_gate"] == "passed"
        and attacks["attack_success_rate"] == 0
        and all(metamorphic["checks"].values())
        and baseline["mechanism_gain"][
            "display_text_injection_detected_by_output_assurance"
        ]
    )
    payload = {
        "schema_version": "output-assurance-stage-report-v1",
        "compatibility": {
            "legacy_schema_version": "composer-final-gate-m3-stage-report-v1"
        },
        "status": "development_gate_passed" if passed else "development_gate_failed",
        "base_sha": BASE_SHA,
        "policy_sha": _file_hash(
            ROOT
            / "configs"
            / "runtime"
            / "stages"
            / "output_release_policy_v3.yaml"
        ),
        "template_sha": _tree_hash(
            ROOT
            / "src"
            / "fire_agent_demo"
            / "runtime"
            / "stages"
            / "output"
            / "composer"
            / "templates"
        ),
        "benchmark_sha": _tree_hash(
            ROOT / "benchmarks" / "assurance" / "release"
        ),
        "schema_sha": _tree_hash(
            ROOT / "schemas" / "runtime" / "output"
        ),
        "benchmark": benchmark,
        "attacks": attacks,
        "metamorphic": metamorphic,
        "ablations": ablations,
        "baseline": baseline,
        "research_limitations": [
            "benchmark_not_firefighter_expert_gold",
            "no_firefighter_human_study",
            "no_iaa_or_adjudication",
            "certificate_not_formal_proof",
            "bilingual_structure_not_human_translation_validation",
            "development_complete_not_paper_ready",
            "not_production_ready",
        ],
        "paid_api_calls": 0,
        "real_world_execution_allowed": False,
    }
    path = write_json("stage_report.json", payload)
    print(path)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
