from fire_agent_demo.control_planes.evaluation.escp.readiness import resolve_readiness_status


def test_successful_required_ci_jobs_are_ready_for_development_merge():
    assert (
        resolve_readiness_status(
            in_ci=True, require_remote_jobs=True, errors=[]
        )
        == "ready_for_development_merge"
    )


def test_successful_local_evidence_remains_conditional():
    assert (
        resolve_readiness_status(
            in_ci=False, require_remote_jobs=False, errors=[]
        )
        == "conditional"
    )
