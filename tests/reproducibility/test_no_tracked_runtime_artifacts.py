import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
def test_generated_runtime_artifacts_are_not_git_tracked():
    tracked = subprocess.run(
        ["git", "ls-files", "outputs/escp_integration"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    assert tracked
    assert all(
        path == "outputs/escp_integration/README.md"
        or path.endswith("/.gitkeep")
        for path in tracked
    )
