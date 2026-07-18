from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "maintenance" / "compare_architecture_behavior.py"


def _module():
    spec = importlib.util.spec_from_file_location("compare_architecture_behavior", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_runtime_projection_retains_authoritative_final_output() -> None:
    module = _module()
    payload = {
        "prediction": {"release_status": "released"},
        "pipeline_trace": {
            "safety_result": {"decision_status": "approved"},
            "hitl_result": {"status": "human_confirmation_not_required"},
            "composition_result": {"display_text": "candidate"},
            "deterministic_final_response": {
                "internal_briefing": {"content_units": ["candidate"]},
                "release_status": "released",
                "visible_content_unit_ids": ["CU_FINAL"],
                "citations": [{"citation_id": "CIT_FINAL"}],
                "display_text": "final",
            },
        },
    }

    projected = module._runtime_behavior_projection(payload)

    trace = projected["pipeline_trace"]
    assert "composition_result" not in trace
    assert "internal_briefing" not in trace["deterministic_final_response"]
    assert trace["deterministic_final_response"]["visible_content_unit_ids"] == [
        "CU_FINAL"
    ]
    assert trace["deterministic_final_response"]["display_text"] == "final"
    assert payload["pipeline_trace"]["composition_result"] == {
        "display_text": "candidate"
    }


def test_assurance_execution_records_all_commands_after_failure(monkeypatch) -> None:
    module = _module()
    calls: list[list[str]] = []

    def fake_run(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        calls.append(command)
        exit_code = 1 if command[1].endswith("run_attacks.py") else 0
        return subprocess.CompletedProcess(command, exit_code, "stdout", "stderr")

    monkeypatch.setattr(module.subprocess, "run", fake_run)
    records = module._run_assurance(smoke=False)

    assert len(calls) == 6
    assert len(records) == 6
    assert [record["exit_code"] for record in records] == [0, 1, 0, 0, 0, 0]


def test_safety_ablation_detail_keys_use_exact_canonical_aliases() -> None:
    module = _module()
    normalized = module._normalize(
        {"M2-no-proof-validation": [{"released": False}]},
        "safety_checker_m2/ablation_results.details",
    )
    assert normalized == {
        "DETERMINISTIC_SAFETY_ASSURANCE_WITHOUT_PROOF_VALIDATION": [
            {"released": False}
        ]
    }
