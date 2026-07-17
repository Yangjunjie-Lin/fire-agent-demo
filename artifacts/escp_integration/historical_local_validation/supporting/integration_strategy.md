Status: historical_pre_commit_local_validation

# Integration strategy

1. Keep `origin/develop@9797503f…` as the sole base.
2. Skip the three patch-equivalent completion commits and the topology-only
   main merge.
3. Semantically replay the unique `8d2c724` content without importing its
   rewritten ancestry.
4. Preserve the existing develop implementation of 4A/4B/4C, deterministic
   risk, constrained Agent Brain, Safety Checker, HITL, composer, and Final
   Gate; extend their one live path with ESCP.
5. Repair the authority chain to Agent Brain candidate proposal → ESCP
   verified selection → deterministic Safety approval.
6. Keep `fire_agent_demo.agent.escp` as the only implementation and
   `agent.espc` as a forwarding compatibility alias.
7. Remove tracked generated JUnit/manifests/experiment outputs. Move historical
   Markdown audits and reports into a clearly marked historical archive.
8. Generate new runtime evidence only under `outputs/escp_integration/`.
9. Do not commit until the requested local test/evaluation sequence and
   manifest validation finish with zero failures.
10. Do not push, create a PR, dispatch a workflow, or update a remote ref.
