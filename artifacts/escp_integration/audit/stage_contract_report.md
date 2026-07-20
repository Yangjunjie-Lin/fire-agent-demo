# Stage contract report

The authoritative stage order is:

```text
input_canonicalizer
incident_parsing
safe_router
selected_module_execution
risk_assessment
agent_brain
escp_candidate_generation
escp_plan_scoring
escp_verification
escp_revision
escp_merge
safety_checker
hitl_gate
deterministic_composer
final_gate
```

`validate_escp_stage_contract` enforces:

- `escp_result` schema `escp-agent-decision-v1`;
- Agent Brain `next_stage=escp`, fusion context source, and ESCP planning
  authority;
- ESCP `next_stage=safety_checker`;
- unique candidate plan IDs and selected-plan membership;
- selected actions contained in the deterministic action catalog;
- selected action ordering equal to the selected plan;
- invalid plans expose no selected actions;
- merged candidates equal ESCP selected actions;
- proof action IDs equal selected action IDs;
- Safety action authority is `escp_verified_selected_actions`;
- Safety-approved actions are a subset of ESCP selected actions;
- ESCP failure clears downstream authority, requires HITL, and fails closed.

The whole-pipeline validator additionally enforces selected-module equality,
zero call counts for disabled modules, mandatory action/block/confirmation
preservation, Composer equality with Safety-approved actions, citation
resolution, Final Gate non-leakage, `real_world_execution_allowed=false`, and
the Agent-Brain-only LLM caller boundary.

Coverage is defined by the pipeline contract tests plus the pipeline, Agent
Brain, robustness, architecture, retrieval, rule, and dynamic-state suites.
Current test counts and outcomes are emitted only in runtime CI artifacts.
