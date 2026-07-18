from scripts.maintenance.check_architecture_convergence import (
    build_architecture_report,
)


def test_every_production_file_has_exactly_one_owner() -> None:
    report = build_architecture_report()
    assert report["metrics"]["multi_stage_file_ownership_count"] == 0
    assert report["findings"]["ownership_issues"] == []
