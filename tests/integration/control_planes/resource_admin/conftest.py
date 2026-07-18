from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from fire_agent_demo.control_planes.resource_admin.config import IndexConfig, ResourceAdminConfig, SafetyConfig, SourceConfig, VisualizationConfig
from fire_agent_demo.control_planes.resource_admin.indexing.index_builder import IndexBuilder


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(item, ensure_ascii=False) + "\n" for item in records), encoding="utf-8")


@pytest.fixture(scope="session")
def mini_control_plane(tmp_path_factory):
    root = tmp_path_factory.mktemp("resource_admin_repo")
    rules = root / "data/processed/4A_cag_rules"; knowledge = root / "data/processed/4B_fire_kg_graphrag"
    write_jsonl(rules / "stable_rules.jsonl", [{"rule_id":"RULE_1","rule_type":"emergency_action","rule_statement":"isolate power","source_chunk_id":"CHK_1","source_id":"SRC_1","review_status":"approved"}])
    write_jsonl(rules / "safety_constraints.jsonl", [{"constraint_id":"SAFE_1","constraint_statement":"do not enter","source_chunk_id":"CHK_1","source_id":"SRC_1","review_status":"approved"}])
    write_jsonl(rules / "sop_templates.jsonl", [{"sop_id":"SOP_1","template":"evacuate","source_chunk_id":"CHK_1","source_id":"SRC_1","review_status":"approved"}])
    write_jsonl(knowledge / "evidence_chunks.jsonl", [{"chunk_id":"CHK_1","text":"authoritative evidence","source_id":"SRC_1","review_status":"approved"}])
    write_jsonl(knowledge / "triples.jsonl", [{"triple_id":"TRIPLE_1","head_entity_id":"ENT_1","tail_entity_id":"ENT_2","relation":"supports","source_chunk_id":"CHK_1","review_status":"approved","confidence":0.9}])
    write_jsonl(knowledge / "entities.jsonl", [{"entity_id":"ENT_1","name":"power","source_id":"SRC_1"},{"entity_id":"ENT_2","name":"isolation","source_id":"SRC_1"}])
    review_path = root / "data/processed/static_update/review_queue.jsonl"
    write_jsonl(review_path, [{"review_item_id":"REV_CAND_1","candidate_id":"CAND_1","source_id":"SRC_1","title":"Candidate","status":"pending","human_review":None,"approved_for_ingestion":False,"stale_in_latest_run":False}])
    bundle = {"schema_version":"fireagent-resource-bundle-v1","bundle_id":"mini_bundle_v1","description":"mini","rule_layer":{"enabled":True,"directory":"data/processed/4A_cag_rules","stable_rules_file":"stable_rules.jsonl","safety_constraints_file":"safety_constraints.jsonl","sop_templates_file":"sop_templates.jsonl","top_k":5},"knowledge_layer":{"enabled":True,"directory":"data/processed/4B_fire_kg_graphrag","evidence_file_candidates":["evidence_chunks.jsonl"],"triple_file_candidates":["triples.jsonl"],"top_k":5,"require_triples":True},"dynamic_layer":{"enabled":True,"default_backend":"none","allow_case_snapshot":True,"allow_cli_snapshot":True,"allow_default_mock":False},"cache":{"preload_at_experiment_start":True,"immutable_during_run":True,"verify_fingerprint_before_run":True},"safety":{"real_world_execution_allowed":False,"allow_runtime_asset_mutation":False,"allow_unreviewed_assets":False}}
    config_path = root / "configs/resources/mini.yaml"; config_path.parent.mkdir(parents=True); config_path.write_text(yaml.safe_dump(bundle), encoding="utf-8")
    experiment = root / "outputs/resource_experiments/run_1/experiment_manifest.json"; experiment.parent.mkdir(parents=True); experiment.write_text(json.dumps({"run_id":"run_1","status":"completed","bundle_id":"mini_bundle_v1","resource_bundle_sha256":"known","runtime_config_sha256":"runtime1","dataset_sha256":"dataset1","report_path":"report.json"}), encoding="utf-8")
    config = ResourceAdminConfig("fireagent-resource-admin-config-v1", "test", IndexConfig(database_path="index.sqlite3"), SourceConfig(("configs/resources/*.yaml",), ("data/processed/4A_cag_rules",), ("data/processed/4B_fire_kg_graphrag",), ("data/processed/static_update/review_queue.jsonl",), ("outputs/resource_experiments",)), VisualizationConfig(output_directory="site"), SafetyConfig(), None, root)
    result = IndexBuilder(config).build(rebuild=True)
    return {"root":root,"config":config,"database":root / "index.sqlite3","result":result,"review":review_path,"bundle":config_path}
