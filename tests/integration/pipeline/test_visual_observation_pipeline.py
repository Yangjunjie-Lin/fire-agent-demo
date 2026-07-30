from __future__ import annotations

from io import BytesIO

from PIL import Image

from fire_agent_demo.runtime.pipeline import PipelineSupervisor, ScenarioRequest
from fire_agent_demo.runtime.stages.context.vision import (
    MockFireVisionAdapter,
    RawDetection,
    RawVisionPrediction,
    VisionProviderConfig,
)
from fire_agent_demo.shared.config import load_runtime_config
from fire_agent_demo.shared.resources import load_resource_bundle


def _png_bytes() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (100, 80), "black").save(buffer, format="PNG")
    return buffer.getvalue()


def _request(
    *, scenario: str, adapter: MockFireVisionAdapter, media: list[dict]
) -> ScenarioRequest:
    vision_config = VisionProviderConfig(
        enabled=True,
        backend="mock",
        risk_policy={
            "visual_risk_weight": 0.2,
            "visual_confidence_weight": 0.1,
            "fire_detection_score": 1.0,
            "smoke_detection_score": 0.75,
            "supported_observation_confidence_score": 0.85,
        },
    )
    return ScenarioRequest(
        scenario=scenario,
        media=media,
        vision_config=vision_config,
        vision_adapter=adapter,
        agent_brain_mode="deterministic",
        resource_bundle=load_resource_bundle(),
        runtime_config=load_runtime_config(),
    )


def test_visual_observation_flows_through_router_registry_and_risk() -> None:
    media = [
        {
            "media_id": "m1",
            "media_type": "image",
            "source_type": "bytes",
            "bytes": _png_bytes(),
        }
    ]
    adapter = MockFireVisionAdapter(
        {"m1": RawVisionPrediction((RawDetection(1, 0.91, (10, 5, 70, 60)),), 100, 80)}
    )
    result = PipelineSupervisor().run(
        _request(scenario="仓库内疑似出现明火。", adapter=adapter, media=media)
    )

    assert result["supervisor_status"] in {"completed", "completed_degraded"}
    assert result["routing_plan"]["visual_observation_routing_provenance"] == {
        "visual_observation_selected": True,
        "selection_reason": "image_media_present",
        "media_count": 1,
    }
    observation = result["visual_observation"]["observations"][0]
    assert observation["summary"]["fire_state"] == "detected"
    assert observation["source"]["source_sha256"]
    registry = result["evidence_registry"]
    assert observation["observation_id"] in registry["visual_observation_ids"]
    assert any(
        node["node_type"] == "FireVisualDetection"
        for node in registry["operational_graph_nodes"]
    )
    assert any(
        edge["relation"] == "OBSERVED_IN"
        for edge in registry["operational_graph_edges"]
    )
    assert any(
        factor["factor"] == "visual_fire_detection"
        for factor in result["risk_assessment"]["risk_factors"]
    )
    assert "image_bytes" not in str(result["agent_output"])
    assert "ultralytics" not in str(result["agent_output"]).lower()


def test_text_visual_conflict_is_preserved_for_downstream_assurance() -> None:
    media = [
        {
            "media_id": "m1",
            "media_type": "image",
            "source_type": "bytes",
            "bytes": _png_bytes(),
        }
    ]
    adapter = MockFireVisionAdapter(
        {"m1": RawVisionPrediction((RawDetection(1, 0.91, (10, 5, 70, 60)),), 100, 80)}
    )
    result = PipelineSupervisor().run(
        _request(
            scenario="文本记录未发现明火，但需要继续核查。",
            adapter=adapter,
            media=media,
        )
    )
    conflicts = result["evidence_registry"]["conflicts"]
    assert any(
        item["conflict_type"] == "text_visual_observation_conflict"
        for item in conflicts
    )
    assert any(item["resolution"] == "unresolved" for item in conflicts)


def test_text_only_request_does_not_select_visual_provider() -> None:
    request = ScenarioRequest(
        scenario="Smoke reported in an electrical room.",
        agent_brain_mode="deterministic",
        resource_bundle=load_resource_bundle(),
        runtime_config=load_runtime_config(),
    )
    result = PipelineSupervisor().run(request)
    assert result["supervisor_status"] == "completed"
    assert (
        result["routing_plan"]["visual_observation_routing_provenance"][
            "visual_observation_selected"
        ]
        is False
    )
    assert "visual_observation" not in result
