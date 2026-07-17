import re
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUNTIME = re.compile(r"(^|/)(junit\.xml|test_summary\.json|test_artifact\.sha256|development_manifest\.json|formal_readiness_report\.json|[^/]*checkpoint[^/]*\.json)$|(^|/)[^/]*(robustness|causal_ablation)[^/]*\.json$")


def test_generated_runtime_artifacts_are_not_git_tracked():
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
    offenders = [path for path in tracked if RUNTIME.search(path.replace("\\", "/"))]
    assert offenders == []
