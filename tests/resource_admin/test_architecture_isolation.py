from pathlib import Path

from fire_agent_demo.shared.paths import PROJECT_ROOT


def test_online_pipeline_does_not_import_resource_admin():
    for relative in ("pipeline", "safe_router", "agent", "composition", "assessment"):
        for path in (PROJECT_ROOT / "src/fire_agent_demo" / relative).rglob("*.py"):
            assert "fire_agent_demo.control_planes.resource_admin" not in path.read_text(encoding="utf-8")


def test_resource_admin_imports_no_llm_or_pipeline_internals():
    root = PROJECT_ROOT / "src/fire_agent_demo/resource_admin"
    text = "\n".join(path.read_text(encoding="utf-8") for path in root.rglob("*.py"))
    assert "fire_agent_demo.shared.llm" not in text
    assert "fire_agent_demo.runtime.pipeline" not in text
