from __future__ import annotations

import math
import sys
import unittest
from pathlib import Path

from fire_agent_demo.shared.paths import REPO_ROOT

SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fire_agent_demo.shared.resources.dynamic_state_validation import (  # noqa: E402
    DynamicStateValidationError,
    validate_dynamic_state_snapshot,
)
from fire_agent_demo.control_planes.scenario_runner.inputs import (  # noqa: E402
    InputError,
    resolve_dynamic_state,
)


def _valid_snapshot(**overrides):
    payload = {
        "schema_version": "fireagent-dynamic-state-v1",
        "source": "case_snapshot",
        "timestamp": "2020-01-15T12:00:00Z",
        "is_realtime": False,
        "routes": {},
        "sensors": {},
        "equipment": {},
        "resources": {},
        "occupancy": {},
    }
    payload.update(overrides)
    return payload


class TestDynamicStateValidation(unittest.TestCase):
    def test_valid_snapshot_passes(self):
        out = validate_dynamic_state_snapshot(
            _valid_snapshot(),
            source_kind="provided_case",
            case_id="CASE_001",
        )
        self.assertEqual(out["schema_version"], "fireagent-dynamic-state-v1")

    def test_missing_source_and_timestamp_fail(self):
        with self.assertRaises(DynamicStateValidationError) as ctx:
            validate_dynamic_state_snapshot(
                {
                    "routes": {},
                    "sensors": {},
                    "equipment": {},
                    "resources": {},
                    "occupancy": {},
                },
                source_kind="provided_cli",
                case_id="CASE_001",
                auto_fill=True,
            )
        message = str(ctx.exception)
        self.assertIn("CASE_001", message)
        self.assertIn("provided_cli", message)
        self.assertIn("source", message)
        self.assertIn("timestamp", message)

    def test_auto_fill_schema_version_when_not_formal(self):
        out = validate_dynamic_state_snapshot(
            {
                "source": "case_snapshot",
                "timestamp": "2020-01-15T12:00:00Z",
                "routes": {},
                "sensors": {},
                "equipment": {},
                "resources": {},
                "occupancy": {},
            },
            source_kind="provided_case",
            formal_mode=False,
            auto_fill=True,
        )
        self.assertEqual(out["schema_version"], "fireagent-dynamic-state-v1")
        self.assertIs(out["is_realtime"], False)

    def test_formal_mode_rejects_missing_schema_version(self):
        with self.assertRaises(DynamicStateValidationError) as ctx:
            validate_dynamic_state_snapshot(
                {
                    "source": "case_snapshot",
                    "timestamp": "2020-01-15T12:00:00Z",
                    "routes": {},
                    "sensors": {},
                    "equipment": {},
                    "resources": {},
                    "occupancy": {},
                },
                source_kind="provided_case",
                case_id="CASE_F",
                formal_mode=True,
                auto_fill=True,
            )
        self.assertIn("schema_version", str(ctx.exception))
        self.assertIn("CASE_F", str(ctx.exception))

    def test_array_subfield_rejected(self):
        with self.assertRaises(DynamicStateValidationError) as ctx:
            validate_dynamic_state_snapshot(
                _valid_snapshot(routes=[]),
                source_kind="provided_case_snapshot",
                case_id="CASE_002",
            )
        message = str(ctx.exception)
        self.assertIn("routes", message)
        self.assertIn("array", message.lower())

    def test_realtime_true_rejected(self):
        with self.assertRaises(DynamicStateValidationError) as ctx:
            validate_dynamic_state_snapshot(
                _valid_snapshot(is_realtime=True),
                source_kind="provided_case",
                case_id="CASE_003",
            )
        self.assertIn("is_realtime", str(ctx.exception))

    def test_nan_rejected(self):
        with self.assertRaises(DynamicStateValidationError) as ctx:
            validate_dynamic_state_snapshot(
                _valid_snapshot(sensors={"a": {"value": math.nan}}),
                source_kind="provided_case",
                case_id="CASE_004",
            )
        self.assertIn("NaN", str(ctx.exception))

    def test_resolve_dynamic_state_validates_before_return(self):
        with self.assertRaises(InputError) as ctx:
            resolve_dynamic_state(
                cli_state=None,
                row={
                    "case_id": "CASE_010",
                    "dynamic_state": {"source": "", "timestamp": "not-a-date"},
                },
                formal_mode=False,
            )
        message = str(ctx.exception)
        self.assertIn("CASE_010", message)
        self.assertIn("provided_case", message)


if __name__ == "__main__":
    unittest.main()
