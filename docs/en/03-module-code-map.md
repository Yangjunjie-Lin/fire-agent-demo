# Module-to-Code Map

M3 composition and release code lives in `src/fire_agent_demo/composition/`;
its strict contracts are in `schemas/composer_final_gate_m3/`.

| Stage | Code |
| --- | --- |
| Input canonicalization | `src/fire_agent_demo/input/canonicalizer.py` |
| SAFE-Router | `src/fire_agent_demo/safe_router/` |
| Selected 4A/4B/4C execution | `src/fire_agent_demo/agent/execution_controller.py` |
| Risk/confidence | `src/fire_agent_demo/assessment/risk_assessment.py` |
| Proof-carrying deterministic composition | `src/fire_agent_demo/composition/briefing_builder.py` |
| Selective Final Gate and release certificate | `src/fire_agent_demo/composition/final_gate.py` |
| Action catalog/envelope | `src/fire_agent_demo/agent/action_catalog.py` |
| Strict decision validation/merge | `decision_validator.py`, `constrained_decision.py` |
| Model boundary | `src/fire_agent_demo/agent/llm_brain.py` |
| Safety M2 facade | `src/fire_agent_demo/agent/safety_checker.py` |
| Safety M2 models/orchestration | `src/fire_agent_demo/agent/safety/models.py`, `service.py` |
| Safety policy/obligations | `src/fire_agent_demo/agent/safety/policy.py`, `obligations.py`, `precedence.py` |
| Safety evidence/state/conflict | `evidence_validator.py`, `temporal_validator.py`, `conflict_resolver.py` |
| Safety repair/assurance | `repair.py`, `assurance.py`, `serialization.py` |
| HITL | `src/fire_agent_demo/agent/human_in_the_loop.py` |
| Composer/Final Gate | `src/fire_agent_demo/composition/` |
| Supervisor/contracts | `src/fire_agent_demo/pipeline/` |
