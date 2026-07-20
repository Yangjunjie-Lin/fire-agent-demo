import json

from scripts.evaluation.live_models.run_agent_brain_matrix import run_agent_brain_matrix


def test_dry_run_writes_reproducible_plan_and_resume_checkpoint(tmp_path) -> None:
    cases = tmp_path / "cases.jsonl"
    cases.write_text(json.dumps({"case_id": "c1", "input": {"scenario": "synthetic fire"}}) + "\n", encoding="utf-8")
    capabilities = tmp_path / "capabilities.json"
    capabilities.write_text(json.dumps({"records": [{"model_requested": "fixture-model", "variant_requested": "medium", "supported": True, "parameter_binding": "top_level", "token_limit_parameter": "max_tokens"}]}), encoding="utf-8")
    run_dir, summary = run_agent_brain_matrix(
        cases_path=cases,
        provider_config="configs/providers/ainsv_openai_compatible.example.yaml",
        experiment_config="configs/evaluation/live_model_capability_v1.yaml",
        capability_manifest=capabilities,
        models=["fixture-model"], variants=["medium"],
        output_root=tmp_path / "predictions", run_id="dry", dry_run=True,
    )
    assert summary["dry_run"] is True
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["real_world_execution_allowed"] is False
    assert manifest["judge_model"] is None
    assert manifest["environment_labels"]["python_version"]
    assert "formal_run_valid" not in summary
    assert not (run_dir / "predictions.jsonl").exists()
