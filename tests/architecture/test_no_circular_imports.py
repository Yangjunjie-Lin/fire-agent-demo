from scripts.maintenance.check_architecture_convergence import (
    build_architecture_report,
)


def test_architecture_owner_graph_is_acyclic() -> None:
    report = build_architecture_report()
    assert report["metrics"]["architecture_import_cycle_count"] == 0
    assert report["findings"]["import_cycles"] == []
