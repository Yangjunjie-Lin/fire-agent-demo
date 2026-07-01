# Demo Guide

## Recommended Prototype Showcase

Use the safe-by-default top-level showcase for the current research prototype:

```powershell
python scripts/showcase_prototype.py --run full
python scripts/showcase_prototype.py --list
```

`scripts/showcase_prototype.py` delegates to the prototype control panel implementation at `scripts/demo/39_demo_prototype_control_panel.py`. The implementation path is kept for traceability; the recommended entrypoint is the showcase launcher.

Default behavior:

- no automatic ingestion
- no processed asset modification
- no LLM demo unless `--allow-llm` is provided
- no real-world execution authorization

## Suggested Walkthrough

```text
Static Knowledge Refresh dry-run
-> Dynamic State / Threshold Event
-> Risk / Confidence Assessment
-> Agent Brain / Evidence Bundle
-> Safety Checker / HITL
-> Optional LLM Briefing + Output Safety
-> Scenario Matrix / Ablation
```

## Module-Level Demos

```powershell
python scripts/demo/32_demo_risk_assessment.py
python scripts/demo/38_demo_graphrag_evidence_trace.py
python scripts/demo/34_demo_scenario_matrix.py
```

Other useful demos:

```powershell
python scripts/demo/29_demo_dynamic_state_db.py
python scripts/demo/33_demo_threshold_event_simulation.py
python scripts/demo/36_demo_evaluation_ablation.py
python scripts/demo/37_demo_compact_evaluation_report.py
```

LLM-related demos remain optional and must not override deterministic safety gates:

```powershell
python scripts/demo/25_demo_llm_briefing.py
python scripts/demo/26_demo_llm_agent_brain.py
python scripts/demo/28_demo_llm_output_safety.py
```

For showcase runs, prefer the control panel so LLM usage is explicit:

```powershell
python scripts/showcase_prototype.py --run 4.3 --allow-llm
```

## Static Refresh / Pipeline

Use dry-run / no-persist style commands for showcase and review:

```powershell
python scripts/pipeline/08_static_update_sampling.py --no-persist
python scripts/pipeline/09_static_update_review_queue.py --no-llm --no-persist
python scripts/pipeline/10_static_update_ingestion_plan.py --no-persist
```

Static Knowledge Refresh does not automatically ingest into 4A / 4B / 4C processed assets.

## Secure Pipeline Showcase

For Crypto Auth, Key Management, Audit Layer, and the secure wrapper:

```powershell
python scripts/showcase_secure_pipeline.py
```

Expected safety boundary:

```text
request_valid: True
response_valid: True
audit_valid: True
real_world_execution_allowed: False
```

This command is the secure pipeline showcase, not the full research prototype showcase.

## Streamlit UI Demo

```powershell
streamlit run app.py
```

The UI remains a manual demo surface. It does not change the project boundary: the output is assistive only, and `real_world_execution_allowed=False` remains intentional.

## Safety Notes

- The LLM does not create evidence IDs.
- The LLM does not add unsupported actions.
- The LLM does not override Safety Checker.
- The LLM does not bypass HITL.
- Safety Checker does not authorize real-world execution.
- Scenario Matrix is designed-case deterministic validation, not a formal benchmark.
