import importlib

from fire_agent_demo.shared.paths import REPO_ROOT

ROOT = REPO_ROOT


def test_primary_escp_import_and_deprecated_espc_alias():
    primary = importlib.import_module("fire_agent_demo.runtime.stages.decision.escp")
    legacy = importlib.import_module("fire_agent_demo.agent.espc")
    assert primary.ESCPConfig is legacy.ESCPConfig
    assert primary.run_escp is legacy.run_escp
    assert legacy.ESPCConfig is primary.ESCPConfig
    assert legacy.run_espc is primary.run_escp


def test_active_code_has_no_dependency_on_legacy_package_spelling():
    offenders = []
    allow = {
        ROOT / "src/fire_agent_demo/agent/espc/__init__.py",
        ROOT / "scripts/evaluation/escp/generate_legacy_reference_report.py",
        ROOT / "configs/architecture/deprecated_imports_v1.yaml",
        ROOT / "configs/architecture/canonical_naming_v1.yaml",
        ROOT / "tests/architecture/test_deprecated_import_registry.py",
        ROOT / "tests/architecture/test_canonical_naming.py",
    }
    for base in (ROOT / "src", ROOT / "scripts", ROOT / "configs", ROOT / ".github"):
        for path in base.rglob("*"):
            if not path.is_file() or "__pycache__" in path.parts:
                continue
            if path in allow:
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue
            if "espc" in text.lower():
                offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []
    assert (ROOT / "scripts/evaluation/escp").is_dir()
    assert (ROOT / "configs/escp").is_dir()


def test_active_schema_versions_use_escp_prefix():
    from fire_agent_demo.runtime.stages.decision.escp import ESCPConfig

    assert ESCPConfig().schema_version.startswith("escp-")
    assert "ESCP" in (
        ROOT / "src/fire_agent_demo/runtime/stages/decision/escp/__init__.py"
    ).read_text(encoding="utf-8")
