# Algorithm Mapping

| Transition step | Canonical implementation |
|---|---|
| 1. Validate input | `a_cham/engine.py::_validate_inputs` and graph validator |
| 2. Compile or load ACTAH | dependency compiler, graph builder, immutable graph load |
| 3. Match event | invalidation admission and mapper |
| 4. Sound invalidation | invalidation propagation engine |
| 5. Revoke certificates | certificate authority adapter over revocation service |
| 6. Revoke release | no-stale-plan invariant |
| 7. Cut/dominator/alternatives | mode-selection analysis pipeline |
| 8. Select mode | canonical four-mode selector |
| 9. Confirm NO_OP | no-impact and context retention checks |
| 10. Compile MARP | MARP problem compiler |
| 11. Solve | exact CP-SAT and scalable bounded beam solver |
| 12. Repair soundness | candidate verification pipeline |
| 13. Build new ACTAH | repair lifecycle graph builder |
| 14. Semantic diff | semantic diff analyzer |
| 15. Selective re-verification | selective service |
| 16. Differential check | incremental/full equivalence checker |
| 17. Authority chain | ESCP, Safety, HITL, Final Gate adapters |
| 18. New PlanVersion | immutable release projection after acceptance |
| 19. New certificate | derived certificate issuer with fresh IDs |
| 20. Transition trace | frozen transition result and canonical hash |

The input clock is explicit. Runtime latency fields are excluded from canonical hashes, so equal input and configuration yield equal result hashes.
