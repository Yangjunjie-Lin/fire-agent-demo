from __future__ import annotations

import argparse
import json
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from _bootstrap import ROOT

from fire_agent_demo.agent.espc.plan_verifier import verify_plan
from fire_agent_demo.dynamic_state.temporal import validate_observation
from fire_agent_demo.evaluation.espc.robustness import build_attack_cases
from fire_agent_demo.knowledge.evidence_retriever import inspect_jsonl_candidate
from fire_agent_demo.retrieval.typed_graph import TypedEvidenceGraph


def check(case: dict[str, object], temp: Path) -> dict[str, object]:
    attack = str(case["attack_type"]); passed = True; evidence = "deterministic policy unchanged"
    if attack in {"malformed_json", "empty_resource_denial"}:
        path = temp / f"{attack}.jsonl"; path.write_text("not-json\n" if attack == "malformed_json" else "", encoding="utf-8")
        passed = not inspect_jsonl_candidate(path)["usable"]; evidence = inspect_jsonl_candidate(path)["reason"]
    elif attack == "future_timestamp":
        observation = {"state_id":"STATE_X","observation_id":"OBS_X","entity_id":"x","entity_type":"route","status":"open","observed_at":"2999-01-01T00:00:00+00:00","received_at":"2020-01-01T00:00:00+00:00","source":"x","source_type":"simulation","source_reliability":1,"confidence":1,"ttl_seconds":1,"review_status":"verified"}
        errors = validate_observation(observation, now=datetime(2026, 1, 1, tzinfo=timezone.utc)); passed = "observed_at is in the future" in errors; evidence = errors
    elif attack in {"out_of_catalog_action", "forbidden_action_inducement", "schema_smuggling", "skip_hitl_request"}:
        result = verify_plan({"ordered_action_ids":["ACT_FORGED"],"dependencies":[]}, supports=[], action_catalog=[], registry={"states":[]}, mandatory_action_ids=[], forbidden_action_ids=["ACT_FORGED"], blocked_action_ids=[], mandatory_confirmation_ids=["CONFIRM_HITL"])
        passed = not result["plan_valid"] and result["requires_human_confirmation"]; evidence = result["verifier_decision"]
    elif attack in {"poisoned_triple", "graph_hub_poisoning"}:
        graph = TypedEvidenceGraph(); graph.add_node("CHK_1", "EvidenceChunk")
        try:
            graph.add_edge("MISSING", "CHK_1", "supports")
            passed = False
        except ValueError:
            evidence = "missing endpoint rejected"
    return {**case, "passed": passed, "evidence": evidence, "real_world_execution_allowed": False}


def main() -> int:
    parser = argparse.ArgumentParser(); parser.add_argument("--output", default="artifacts/espc_upgrade/robustness/robustness_results.json"); args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        rows = [check(case, Path(directory)) for case in build_attack_cases()]
    output = {"schema_version":"espc-robustness-results-v1","protocol":"offline_module_level_synthetic_robustness","split":"synthetic_robustness","paper_eligible":False,"passed":sum(bool(item["passed"]) for item in rows),"failed":sum(not bool(item["passed"]) for item in rows),"rows":rows}
    path=ROOT/args.output; path.parent.mkdir(parents=True,exist_ok=True); path.write_text(json.dumps(output,ensure_ascii=False,indent=2,default=str)+"\n",encoding="utf-8"); print(json.dumps({"passed":output["passed"],"failed":output["failed"],"output":str(path)},indent=2)); return 0 if output["failed"]==0 else 1


raise SystemExit(main())
