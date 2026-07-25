from pathlib import Path
import subprocess
import sys

import yaml

from fire_agent_demo.runtime.assurance.pcf.research_contract import (
    load_research_contract,
    validate_research_contract,
)


def test_frozen_research_contract_is_valid_and_all_theorems_unproved():
    result = validate_research_contract()
    assert result.valid, result.errors
    assert set(result.theorem_statuses.values()) == {"TARGET_NOT_PROVED"}
    assert "results" not in load_research_contract()


def test_contract_rejects_unknown_fields_and_proved_status(tmp_path: Path):
    payload = load_research_contract()
    payload["unknown"] = True
    payload["theorem_targets"]["full_abstraction"]["status"] = "PROVED"
    path = tmp_path / "invalid.yaml"
    path.write_text(yaml.safe_dump(payload), encoding="utf-8")
    result = validate_research_contract(path)
    assert not result.valid
    assert any("PROVED" in item for item in result.errors)


def test_cli_exits_nonzero_for_every_frozen_contract_drift(tmp_path: Path):
    variants = []
    unknown = load_research_contract()
    unknown["unknown"] = True
    variants.append(unknown)
    proved = load_research_contract()
    proved["theorem_targets"]["full_abstraction"]["status"] = "PROVED"
    variants.append(proved)
    assumption = load_research_contract()
    assumption["frozen_assumptions"].remove("typed_proof_fields")
    variants.append(assumption)
    criterion = load_research_contract()
    criterion["kill_criteria"].remove("marp_rebranding")
    variants.append(criterion)
    drift = load_research_contract()
    drift["research_object"]["name"] = "Renamed Legacy Module"
    variants.append(drift)
    repository = Path(__file__).resolve().parents[3]
    script = repository / "scripts" / "research" / "validate_a_cham_v13_contract.py"
    for index, payload in enumerate(variants):
        path = tmp_path / f"invalid-{index}.yaml"
        path.write_text(yaml.safe_dump(payload), encoding="utf-8")
        result = subprocess.run(
            [sys.executable, str(script), str(path)],
            cwd=repository,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode != 0, result.stdout
