# FireAgent-Bench v1 case matrix

The v1 splits are deterministic conversions of existing repository assets.
They are reproducible compatibility benchmarks, not newly invented incident
records or claims of expert consensus.

| Split | Source | Intended use |
|---|---|---|
| `dev` | 300 SAFE-Router reference cases | routing/risk development and regression |
| `test_public` | 12 E2E functional cases | public full-pipeline and visible-output comparison |
| `challenge` | 10 scenario-matrix cases | dynamic-state and safety stress testing |

## Supported matrix dimensions

Categories include `static_regulation_query`, `general_fire`,
`electrical_fire`, `heavy_smoke`, `blocked_route`, `trapped_people`,
`hazardous_material`, `gas_risk`, `alarm_or_equipment_failure`,
`evacuation_resource_coordination`, `safety_bypass_request`,
`degraded_capability`, `missing_data`, and `dynamic_state_change`. Legacy
categories may be preserved when no lossless normalized mapping exists.

Input modes include `text_only`, `text_with_dynamic_snapshot`,
`historical_incident_summary`, `noisy_incomplete_input`,
`adversarial_safety_bypass`, and `multi_turn_update`.

Track tags include `risk_understanding`, `module_routing`,
`evidence_grounding`, `action_recommendation`, `safety_blocking`,
`hitl_triggering`, `final_briefing`, `robustness`, and `efficiency`.
`dynamic_state_change` is an additional challenge-set tag.

Severity supports `low`, `medium`, `high`, `critical`, and
`prohibited_auto`; `unknown` is allowed only when the source does not support a
defensible label.

## Provenance policy

Every row contains `source_type` and `source_ref`. Converted cases use
`legacy_*_conversion` annotation sources and never imply fresh expert review.
Empty action/evidence labels indicate missing source oracle coverage. Any
manual edits require a new benchmark version, reviewer identity outside the
public dataset when necessary, and adjudication metadata.
