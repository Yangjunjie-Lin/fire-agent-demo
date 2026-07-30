import json
import subprocess
import sys
from pathlib import Path

from fire_agent_demo.runtime.assurance.pcf import (
    FullCertificationHistory,
    ProofCommitment,
    ProofCommitmentFrontier,
)
from fire_agent_demo.runtime.assurance.pcf.validation import (
    validate_against_schema,
    validate_commitment,
    validate_frontier,
    validate_history,
)

from .conftest import selection_for


def test_all_strict_schemas_validate_and_round_trip(history, frontier):
    validate_history(history)
    validate_commitment(history.proof_commitments[0])
    validate_frontier(frontier)
    assert FullCertificationHistory.from_dict(history.to_dict()) == history
    assert ProofCommitment.from_dict(history.proof_commitments[0].to_dict()) == history.proof_commitments[0]
    restored = ProofCommitmentFrontier.from_dict(frontier.to_dict())
    assert restored.canonical_hash == frontier.canonical_hash


def test_schemas_reject_unknown_root_fields(history):
    payload = history.to_dict()
    payload["unexpected"] = True
    try:
        validate_against_schema(payload, "full_certification_history_v1.schema.json")
    except ValueError as exc:
        assert "Additional properties" in str(exc)
    else:
        raise AssertionError("schema accepted an unknown field")


def test_fixture_validation_and_encoding_clis(frontier, tmp_path: Path):
    repository = Path(__file__).resolve().parents[3]
    fixture = tmp_path / "frontier.json"
    fixture.write_text(json.dumps(frontier.to_dict(), indent=2), encoding="utf-8")
    for script_name in ("validate_pcf_fixture.py", "check_pcf_encoding_invariance.py"):
        result = subprocess.run(
            [sys.executable, str(repository / "scripts" / "research" / script_name), str(fixture)],
            cwd=repository,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.returncode == 0, result.stdout + result.stderr


def test_shadow_export_cli_requires_or_uses_explicit_selection(history, tmp_path: Path):
    repository = Path(__file__).resolve().parents[3]
    history_path = tmp_path / "history.json"
    selection_path = tmp_path / "selection.json"
    without_selection = tmp_path / "not-compiled.json"
    with_selection = tmp_path / "compiled.json"
    history_path.write_text(json.dumps(history.to_dict()), encoding="utf-8")
    selection_path.write_text(
        json.dumps(selection_for(history).to_dict()), encoding="utf-8"
    )
    script = repository / "scripts" / "research" / "export_pcf_shadow_fixture.py"
    first = subprocess.run(
        [sys.executable, str(script), "--history", str(history_path),
         "--output", str(without_selection)],
        cwd=repository, capture_output=True, text=True, check=False,
    )
    assert first.returncode == 0, first.stdout + first.stderr
    assert json.loads(without_selection.read_text(encoding="utf-8"))["status"] == "PCF_NOT_COMPILED"
    second = subprocess.run(
        [sys.executable, str(script), "--history", str(history_path),
         "--selection", str(selection_path), "--output", str(with_selection)],
        cwd=repository, capture_output=True, text=True, check=False,
    )
    assert second.returncode == 0, second.stdout + second.stderr
    exported = json.loads(with_selection.read_text(encoding="utf-8"))
    assert exported["status"] == "PCF_COMPILED"
    validate_frontier(ProofCommitmentFrontier.from_dict(exported["pcf"]))
