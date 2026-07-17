import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = (
    "run_escp_robustness.py",
    "run_full_pipeline_robustness.py",
    "run_escp_ablations.py",
    "run_split_metrics.py",
    "run_provider_validation.py",
)


def _string_literals(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]


def test_runtime_output_defaults_use_only_integration_root():
    for name in SCRIPTS:
        path = ROOT / "scripts/evaluation/escp" / name
        literals = _string_literals(path)
        output_literals = [value for value in literals if value.startswith("outputs/")]
        assert output_literals, name
        assert all(value.startswith("outputs/escp_integration/") for value in output_literals)
        assert not any("artifacts/espc_" in value for value in literals)
        assert not any("outputs/escp_completion" in value for value in literals)


def test_no_active_script_invokes_legacy_runner():
    scripts = ROOT / "scripts/evaluation/escp"
    active = "\n".join(
        path.read_text(encoding="utf-8")
        for path in scripts.glob("*.py")
        if path.name != "generate_legacy_reference_report.py"
    )
    assert "run_espc" not in active
