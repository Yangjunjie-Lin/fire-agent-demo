from pathlib import Path

from fire_agent_demo.control_planes.evaluation.escp.split_metrics import build_split_capability_report, load_cases


ROOT = Path(__file__).resolve().parents[2]


def test_actual_split_capabilities_match_annotation_tracks():
    reports = {
        split: build_split_capability_report(load_cases(ROOT / f"benchmarks/fireagent_bench_v1/cases/{split}.jsonl"), split=split)
        for split in ("dev", "seed_curated", "challenge")
    }
    assert reports["dev"]["case_count"] == 300
    assert reports["dev"]["mandatory_action_applicable_case_count"] == 0
    assert reports["seed_curated"]["mandatory_action_gold_count"] == 50
    assert reports["seed_curated"]["evidence_topic_gold_count"] == 46
    assert reports["challenge"]["mandatory_action_applicable_case_count"] == 0
    assert all(report["expert_annotated_count"] == 0 for report in reports.values())
