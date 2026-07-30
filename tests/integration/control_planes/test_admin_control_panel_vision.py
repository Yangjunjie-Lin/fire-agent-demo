from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[3]
SCRIPT = REPO_ROOT / "scripts" / "admin" / "01_admin_control_panel_v2.py"


def _load_admin_module():
    spec = importlib.util.spec_from_file_location("test_admin_control_panel_v2", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_admin_control_panel_delegates_image_to_canonical_pipeline() -> None:
    module = _load_admin_module()
    context = module.build_admin_context_from_run_scenario_pipeline(
        "Warehouse fire report.",
        image="missing-research-image.png",
        vision_config="configs/runtime/stages/vision_provider_v1.yaml",
    )
    provenance = context["routing_plan"]["visual_observation_routing_provenance"]
    observation = context["visual_observation"]["observations"][0]
    assert provenance["visual_observation_selected"] is True
    assert observation["status"] == "invalid_input"
    assert observation["summary"]["fire_state"] == "unknown"
    assert context["image_observation"] == {
        "selected": True,
        "research_only": True,
        "no_real_world_alerting": True,
    }
    assert context["real_world_execution_allowed"] is False
    assert context["allow_persist"] is False
