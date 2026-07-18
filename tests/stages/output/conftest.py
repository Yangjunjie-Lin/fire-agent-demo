from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from fire_agent_demo.control_planes.evaluation.assurance.fixtures import (
    _certificate,
    make_context,
    run_m3,
    run_release_assurance_case,
)


@pytest.fixture
def approved_context() -> dict[str, Any]:
    return make_context()


@pytest.fixture
def approved_result(approved_context: dict[str, Any]) -> dict[str, Any]:
    return run_release_assurance_case(deepcopy(approved_context))


__all__ = [
    "_certificate",
    "approved_context",
    "approved_result",
    "make_context",
    "run_m3",
    "run_release_assurance_case",
]
