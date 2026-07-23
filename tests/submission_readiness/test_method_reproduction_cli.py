from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[2]
METHOD_SCRIPT = REPO_ROOT / "scripts" / "a_cham" / "run_method_reproduction_v1.py"
CANONICAL = (
    REPO_ROOT
    / "research_artifacts"
    / "a_cham_method_reproduction_v1"
    / "runs"
    / "offline-method-v1-seed-20260722"
)


def tree_hash(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def test_temporary_reproduction_matches_canonical_without_modifying_it(
    tmp_path: Path,
) -> None:
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    environment["FIREAGENT_OFFLINE_METHOD_REPRODUCTION"] = "1"
    before = tree_hash(CANONICAL)
    process = subprocess.run(
        [
            sys.executable,
            str(METHOD_SCRIPT),
            "--output-root",
            str(tmp_path / "reproduction"),
            "--compare-to-canonical",
        ],
        cwd=tmp_path,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert process.returncode == 0, process.stderr
    result = json.loads(process.stdout.splitlines()[-1])
    comparison = result["canonical_comparison"]
    assert comparison["same_config"] is True
    assert comparison["same_semantic_result_hash"] is True
    assert comparison["same_semantic_file_checksums"] is True
    # Raw bytes expose the canonical Windows CRLF versus POSIX LF diagnostic;
    # semantic file checksums are the cross-platform reproducibility gate.
    assert isinstance(comparison["same_file_checksums"], bool)
    assert tree_hash(CANONICAL) == before
