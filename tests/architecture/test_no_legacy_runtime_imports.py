from scripts.maintenance.check_architecture_convergence import (
    build_architecture_report,
)


def test_canonical_production_has_no_legacy_imports() -> None:
    report = build_architecture_report()
    assert report["metrics"]["production_legacy_import_count"] == 0
    assert report["findings"]["legacy_production_imports"] == []


def test_only_agent_brain_imports_online_llm_transport() -> None:
    report = build_architecture_report()
    assert report["metrics"]["non_agent_brain_online_llm_import_count"] == 0
    assert report["findings"]["llm_boundary_violations"] == []
