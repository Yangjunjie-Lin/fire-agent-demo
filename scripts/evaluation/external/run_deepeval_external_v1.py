#!/usr/bin/env python3
"""Run DeepEval External Evaluation v1 on completed artifacts."""

from _bootstrap import REPO_ROOT  # noqa: F401

from fire_agent_demo.control_planes.evaluation.external.deepeval_v1.runner import cli_main

if __name__ == "__main__":
    raise SystemExit(cli_main())
