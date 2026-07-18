from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT


ALLOWED_TRACKED = {
    "outputs/architecture_consolidation/README.md",
    "outputs/architecture_consolidation/summary.json",
    "outputs/architecture_consolidation/final_migration_summary.json",
    "outputs/architecture_consolidation/residual_issues.json",
    "outputs/architecture_consolidation/.gitkeep",
}


def test_no_tracked_generated_architecture_artifacts() -> None:
    tracked = [
        path.replace("\\", "/")
        for path in __import__("subprocess")
        .check_output(
            [
                "git",
                "ls-files",
                "--",
                "outputs/architecture_consolidation",
                "outputs/architecture_convergence_m4",
            ],
            cwd=REPO_ROOT,
            text=True,
        )
        .splitlines()
    ]
    offenders = [
        path
        for path in tracked
        if path.startswith("outputs/architecture_convergence_m4/")
        or (
            path.startswith("outputs/architecture_consolidation/")
            and path not in ALLOWED_TRACKED
            and not path.endswith("/.gitkeep")
        )
    ]
    assert offenders == [], offenders
    assert (
        sum(
            1
            for path in tracked
            if path.startswith("outputs/architecture_convergence_m4/")
            or (
                path.startswith("outputs/architecture_consolidation/")
                and path not in ALLOWED_TRACKED
            )
        )
        == 0
    )


def test_tracked_generated_architecture_artifact_count_is_zero() -> None:
    tracked = __import__("subprocess").check_output(
        ["git", "ls-files", "--", "outputs/architecture_convergence_m4"],
        cwd=REPO_ROOT,
        text=True,
    ).splitlines()
    tracked_generated_architecture_artifact_count = len(tracked)
    assert tracked_generated_architecture_artifact_count == 0
