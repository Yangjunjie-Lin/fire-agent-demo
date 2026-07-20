from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[4]


def test_main_import_and_mock_judge_work_when_deepeval_is_blocked() -> None:
    script = r'''
import importlib.abc
import sys

class BlockDeepEval(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "deepeval" or fullname.startswith("deepeval."):
            raise ModuleNotFoundError("deepeval intentionally blocked")
        return None

sys.meta_path.insert(0, BlockDeepEval())
import fire_agent_demo
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1 import PROTOCOL
from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.providers.mock_judge import MockJudge
assert PROTOCOL == "deepeval_external_blackbox_v1"
assert MockJudge({"fixed_score": 0.8}).evaluate("answer_relevancy", {}).score == 0.8
assert not any(name == "deepeval" or name.startswith("deepeval.") for name in sys.modules)
'''
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join((str(REPO_ROOT / "src"), str(REPO_ROOT)))
    completed = subprocess.run(
        [sys.executable, "-c", script],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
