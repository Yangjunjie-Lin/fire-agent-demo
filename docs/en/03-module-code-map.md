# Module-to-Code Map

| Stage | Code |
| --- | --- |
| Input canonicalization | `src/fire_agent_demo/input/canonicalizer.py` |
| SAFE-Router | `src/fire_agent_demo/safe_router/` |
| Selected 4A/4B/4C execution | `src/fire_agent_demo/agent/execution_controller.py` |
| Risk/confidence | `src/fire_agent_demo/assessment/risk_assessment.py` |
| Action catalog/envelope | `src/fire_agent_demo/agent/action_catalog.py` |
| Strict decision validation/merge | `decision_validator.py`, `constrained_decision.py` |
| Model boundary | `src/fire_agent_demo/agent/llm_brain.py` |
| Safety/HITL | `safety_checker.py`, `human_in_the_loop.py` |
| Composer/Final Gate | `src/fire_agent_demo/composition/` |
| Supervisor/contracts | `src/fire_agent_demo/pipeline/` |
