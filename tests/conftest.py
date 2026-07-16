from __future__ import annotations

import subprocess

import pytest


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    return result.stdout.strip()


@pytest.fixture(scope="session", autouse=True)
def junit_git_traceability(record_testsuite_property):
    record_testsuite_property("git_commit_sha", _git("rev-parse", "HEAD"))
    record_testsuite_property("git_branch", _git("branch", "--show-current") or "detached")
    record_testsuite_property("real_world_execution_allowed", "false")
    record_testsuite_property("paid_api_calls", "0")
