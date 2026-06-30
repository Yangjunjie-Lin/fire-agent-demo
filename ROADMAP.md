# Roadmap

## Completed

- Data foundation
- 4A stable rules
- 4B KG / GraphRAG-ready retrieval
- 4C dynamic tools
- Agent Brain
- Response Composer
- Safety Checker
- Human-in-the-loop
- Final Response Composer
- Crypto Auth v1.1
- Audit Layer v1
- Key Management v1
- Secure Full Pipeline Orchestrator
- LLM-assisted Briefing v1
- Secure Pipeline selectable Agent Brain mode
- LLM Output Safety Checker visibility
- Dynamic State Database demo
- DB-backed dynamic tools in the behavior and secure pipeline
- DB-backed resource and team state

## Terminology and Evaluation Notes

- Safety Checker `operator_gate` represents safety screening and decision-support gating. It does not authorize execution; execution authority belongs to an external authorized command structure.
- Risk signal metadata is split into `hazard_flags`, `uncertainty_flags`, and compatibility/display `all_risk_signals`.
- `confidence_score` means decision readiness confidence, combining evidence support, dynamic state confidence, freshness, and human confirmation readiness.
- Event `severity` is threshold-event trigger severity, not the final `risk_score`.
- The scenario matrix is a five-case designed sanity validation set, not a formal benchmark or 100% accuracy claim.
- `unsafe_suggestion_rate` is currently a heuristic unsafe suggestion rate.
- `blocked_action_correctness` currently measures recall for expected safety blocks, not precision.

## Next

- Better evidence-action binding in Agent Brain and Final Response Composer.
- Clarify or deduplicate Agent Brain fine-grained confirmations and Safety Checker policy-level confirmations in operator-facing output.
- Move scenario matrix evaluation logic into `src/fire_agent_demo/evaluation/scenario_matrix.py`, leaving demo scripts as thin CLI wrappers.
- Real vector index for evidence retrieval.
- Neo4j or NetworkX graph backend for richer KG path expansion.
- LLM integration under deterministic safety and human-review constraints.
- Review workflow for candidate rules, entities, relations, and KG triples.

## Longer Term

- Broader fire regulation, SOP, ERP, CERT, and incident case coverage.
- Multilingual evidence retrieval with controlled terminology.
- Feedback loop from incident review to new cases, KG updates, and human validation.
- Carefully scoped integrations with real sensors, BIM, GIS, or dispatch systems while preserving human authority.
