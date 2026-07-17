# Current branch audit

- Current HEAD: `8cb713803bad7029a25ed694d8b9e156943f4711`
- origin/develop: `8cb713803bad7029a25ed694d8b9e156943f4711`
- origin/main: `65ce3f737a2e8978e4a5d1af8e98f865f64bacee`
- merge base: `0990f8d4891fc2be446d2ca7dede8c619c789987`
- divergence (main, develop): `1	1`
- working tree dirty: `true`
- Safety Checker authoritative action field: `agent_output.candidate_actions`, replaced by verified `espc_selected_actions`
- HybridRetriever main-chain call: integrated in `retrieve_evidence`
- TypedEvidenceGraph PPR/expansion: integrated; hierarchy: integrated; reranker: disabled/degraded by default
- temporal store/materializer: integrated in tool runner and evidence registry
- test report traceable: `23c499ffd994b58bd78583815cf77325821d65b9d433da76f9f45d937c5348ab`

ESPC files (13):
- `src/fire_agent_demo/agent/espc/__init__.py`
- `src/fire_agent_demo/agent/espc/candidate_planner.py`
- `src/fire_agent_demo/agent/espc/conflict_policy.py`
- `src/fire_agent_demo/agent/espc/merger.py`
- `src/fire_agent_demo/agent/espc/models.py`
- `src/fire_agent_demo/agent/espc/plan_verifier.py`
- `src/fire_agent_demo/agent/espc/retrieval_policy.py`
- `src/fire_agent_demo/agent/espc/schema.py`
- `src/fire_agent_demo/agent/espc/support_paths.py`
- `src/fire_agent_demo/agent/espc/trace.py`
- `src/fire_agent_demo/agent/espc/typed_graph.py`
- `src/fire_agent_demo/agent/espc/uncertainty.py`
- `tests/modules/agent/test_espc_planning.py`
