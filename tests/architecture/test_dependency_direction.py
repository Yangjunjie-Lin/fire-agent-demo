from scripts.maintenance.check_architecture_convergence import (
    build_architecture_report,
)


def test_canonical_dependency_direction_is_respected() -> None:
    report = build_architecture_report()
    assert report["metrics"]["forbidden_dependency_count"] == 0
    assert report["findings"]["forbidden_dependencies"] == []
