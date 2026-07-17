import importlib.util
from pathlib import Path


CONFTEXT = Path(__file__).resolve().parents[1] / "conftest.py"


def _load_checkout_metadata():
    spec = importlib.util.spec_from_file_location("escp_tests_conftest", CONFTEXT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._checkout_metadata


def test_checkout_metadata_comes_from_explicit_ci_environment(monkeypatch):
    checkout_metadata = _load_checkout_metadata()
    values = {
        "CHECKOUT_MODE": "pull_request_merge",
        "HEAD_BRANCH_SHA": "a" * 40,
        "BASE_BRANCH_SHA": "b" * 40,
        "GITHUB_EVENT_NAME": "pull_request",
        "GITHUB_HEAD_REF": "codex/escp-completion-integration",
        "GITHUB_BASE_REF": "develop",
    }
    for name, value in values.items():
        monkeypatch.setenv(name, value)
    assert checkout_metadata() == {
        "git_checkout_mode": "pull_request_merge",
        "git_head_branch_sha": "a" * 40,
        "git_base_branch_sha": "b" * 40,
        "github_event_name": "pull_request",
        "github_head_ref": "codex/escp-completion-integration",
        "github_base_ref": "develop",
    }
