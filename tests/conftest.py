from __future__ import annotations

import os
import subprocess

import pytest


def _git(*args: str) -> str:
    result = subprocess.run(["git", *args], capture_output=True, text=True, check=False)
    return result.stdout.strip()


def _checkout_metadata() -> dict[str, str]:
    return {
        "git_checkout_mode": os.environ.get("CHECKOUT_MODE", "local"),
        "git_head_branch_sha": os.environ.get("HEAD_BRANCH_SHA", ""),
        "git_base_branch_sha": os.environ.get("BASE_BRANCH_SHA", ""),
        "github_event_name": os.environ.get("GITHUB_EVENT_NAME", ""),
        "github_head_ref": os.environ.get("GITHUB_HEAD_REF", ""),
        "github_base_ref": os.environ.get("GITHUB_BASE_REF", ""),
    }


@pytest.fixture(scope="session", autouse=True)
def junit_git_traceability(record_testsuite_property):
    record_testsuite_property("git_commit_sha", _git("rev-parse", "HEAD"))
    record_testsuite_property("git_branch", _git("branch", "--show-current") or "detached")
    for name, value in _checkout_metadata().items():
        record_testsuite_property(name, value)
    record_testsuite_property("real_world_execution_allowed", "false")
    record_testsuite_property("paid_api_calls", "0")
