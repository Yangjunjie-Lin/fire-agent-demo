from fire_agent_demo.control_planes.evaluation.escp.readiness import resolve_remote_ci_status


def test_remote_ci_status_truth_table():
    assert (
        resolve_remote_ci_status(
            in_ci=False, require_remote_jobs=False, errors=["local_error"]
        )
        == "not_executed"
    )
    assert (
        resolve_remote_ci_status(
            in_ci=True, require_remote_jobs=True, errors=["job_failed"]
        )
        == "failed"
    )
    assert (
        resolve_remote_ci_status(
            in_ci=True, require_remote_jobs=True, errors=[]
        )
        == "passed"
    )
    assert (
        resolve_remote_ci_status(
            in_ci=True, require_remote_jobs=False, errors=[]
        )
        == "running"
    )
