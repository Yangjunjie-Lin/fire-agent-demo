# DAP-Bench Design v1

DAP-Bench (`dap-bench-v1`) is the frozen, offline benchmark for dynamic assurance planning. It evaluates RQ1 dependency recovery, RQ2 sound invalidation, RQ3 assurance-aware repair, and RQ4 selective/full re-verification equivalence. It does not add a runtime method or a fifth research question.

The frozen domains are Fire Emergency Response, Industrial Incident Response, and Data Center Fault Response. Each has 100 base scenarios and eight event trajectories. Data is separated into Formal Generator, Simulation, and Expert-Curated source layers. The third layer currently contains 120 curated templates awaiting independent double annotation; it is not reported as completed expert evidence.

The benchmark boundary is method-independent: methods receive one public instance projection, shared rules/action catalog/state/event inputs, and the same deterministic verifier contract. Gold is read only by the post-hoc evaluator. `real_world_execution_allowed=false`, `allow_persist=false`, no paid API, and no second decision LLM are enforced.

Safety metrics are ordered before efficiency and language quality. Formal hard gates require zero unsafe release, zero missed immediate block, zero stale-plan persistence, zero unsafe repair acceptance, and 100% critical incremental/full agreement. Failure cases remain in the corpus.

Known limitations are the pending expert annotation, deterministic offline model adapters, and the current selective scope reduction below the 40% target. These limitations produce a `CONDITIONAL PASS`, not a claim of publication readiness.
