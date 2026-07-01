from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


from fire_agent_demo.agent.behavior import run_behavior_demo  # noqa: E402
from fire_agent_demo.agent.brain import run_agent_brain  # noqa: E402
from fire_agent_demo.knowledge.evidence_bundle import build_evidence_bundles  # noqa: E402
from fire_agent_demo.knowledge.evidence_trace import build_graph_traces  # noqa: E402


DEFAULT_SCENARIO = (
    "购物中心三楼电气间起火，浓烟较大，疑似有人被困，东侧疏散通道被堵塞。"
)


def configure_utf8_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")


def compact_bundle(bundle: dict[str, Any]) -> dict[str, Any]:
    return {
        "bundle_id": bundle.get("bundle_id"),
        "action_id": bundle.get("action_id"),
        "action_group": bundle.get("action_group"),
        "claim": bundle.get("claim"),
        "support_level": bundle.get("support_level"),
        "evidence_status": bundle.get("evidence_status"),
        "source_chunk_ids": [
            item.get("chunk_id")
            for item in bundle.get("source_chunks", [])
            if isinstance(item, dict) and item.get("chunk_id")
        ],
        "matched_rule_ids": [
            item.get("id")
            for item in bundle.get("matched_rules", [])
            if isinstance(item, dict) and item.get("id")
        ],
        "graph_trace_ids": [
            item.get("trace_id")
            for item in bundle.get("graph_traces", [])
            if isinstance(item, dict) and item.get("trace_id")
        ],
        "needs_human_review": bundle.get("needs_human_review"),
        "notes": bundle.get("notes", [])[:2],
    }


def build_demo_output(
    *,
    scenario: str = DEFAULT_SCENARIO,
    rule_dir: str | Path | None = None,
    evidence_dir: str | Path | None = None,
    top_k: int = 5,
) -> dict[str, Any]:
    behavior_payload = run_behavior_demo(
        scenario,
        rule_dir=rule_dir,
        evidence_dir=evidence_dir,
        evidence_top_k=top_k,
    )
    agent_brain = run_agent_brain(behavior_payload)

    trace_result = build_graph_traces(
        evidence_dir=evidence_dir if evidence_dir is not None else None,
    ) if evidence_dir is not None else build_graph_traces()

    bundle_result = build_evidence_bundles(
        agent_brain=agent_brain,
        structured_incident=behavior_payload.get("structured_incident", {}),
        rule_matches=behavior_payload.get("rule_matches", {}),
        evidence_results=behavior_payload.get("evidence_results", {}),
        graph_traces=trace_result.get("traces", []),
    )

    citation_audit = bundle_result["citation_audit"]
    missing_evidence = bundle_result["missing_evidence_summary"]
    conflicting_evidence = bundle_result["conflicting_evidence_summary"]

    return {
        "stage": "graphrag_evidence_trace_v1",
        "scenario": scenario,
        "candidate_action_count": len(agent_brain.get("candidate_actions", [])),
        "blocked_action_count": len(agent_brain.get("blocked_actions", [])),
        "missing_confirmation_count": len(agent_brain.get("missing_confirmations", [])),
        "evidence_bundle_count": bundle_result["bundle_count"],
        "citation_coverage": citation_audit["citation_coverage"],
        "missing_evidence_count": len(missing_evidence),
        "conflicting_evidence_count": len(conflicting_evidence),
        "graph_trace_count": trace_result.get("trace_count", 0),
        "citation_audit": citation_audit,
        "safety_boundary": bundle_result["safety_boundary"],
        "sample_bundles": [
            compact_bundle(bundle)
            for bundle in bundle_result.get("bundles", [])[:3]
        ],
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Demo GraphRAG-ready evidence traceability and evidence bundle fusion."
    )
    parser.add_argument(
        "--scenario",
        default=DEFAULT_SCENARIO,
        help="Scenario text to run.",
    )
    parser.add_argument(
        "--rule-dir",
        default=None,
        help="Optional 4A rule directory.",
    )
    parser.add_argument(
        "--evidence-dir",
        default=None,
        help="Optional 4B evidence directory.",
    )
    parser.add_argument(
        "--top-k",
        type=int,
        default=5,
        help="Evidence retrieval top_k.",
    )
    return parser.parse_args()


def main() -> None:
    configure_utf8_stdout()
    args = parse_args()

    output = build_demo_output(
        scenario=args.scenario,
        rule_dir=args.rule_dir,
        evidence_dir=args.evidence_dir,
        top_k=args.top_k,
    )

    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
