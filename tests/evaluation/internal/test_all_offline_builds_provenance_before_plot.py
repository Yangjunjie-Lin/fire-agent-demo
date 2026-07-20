from scripts.evaluation.internal import run_internal_system_evaluation as entrypoint


def test_all_offline_builds_provenance_before_aggregate_and_plot(
    tmp_path, monkeypatch
):
    events = []

    def stage(name):
        def run(argv):
            events.append(name)
            return 0

        return run

    monkeypatch.setattr(entrypoint, "benchmark_main", stage("benchmark"))
    monkeypatch.setattr(entrypoint, "security_main", stage("security"))
    monkeypatch.setattr(entrypoint, "robustness_main", stage("robustness"))
    monkeypatch.setattr(entrypoint, "ablations_main", stage("ablations"))
    monkeypatch.setattr(entrypoint, "aggregate_main", stage("aggregate"))
    monkeypatch.setattr(entrypoint, "_plot_main", stage("plot"))
    monkeypatch.setattr(entrypoint, "refuse_forbidden_imports", lambda: None)
    monkeypatch.setattr(
        entrypoint,
        "build_development_provenance_fixture",
        lambda output: events.append("development-provenance-fixture"),
    )

    assert (
        entrypoint.main(["--output-root", str(tmp_path), "all-offline"])
        == 0
    )
    assert events == [
        "benchmark",
        "security",
        "robustness",
        "ablations",
        "development-provenance-fixture",
        "aggregate",
        "plot",
    ]
