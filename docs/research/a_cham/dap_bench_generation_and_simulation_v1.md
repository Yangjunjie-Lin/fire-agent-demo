# Generation and Simulation v1

`benchmarks/dap_bench/generator/` is independent from A-CHAM and contains the frozen configuration, topology vocabulary, event generation, semantic oracle, validation, seed schedule, and manifests. `FormalGenerator` never imports `fire_agent_demo.runtime`; it produces ACTAH-like nodes/edges, state, plans, certificates, events, impact, mode, exact repair, full verification, and selective/full gold from its own finite-state semantics.

The seed schedule is `10031 + domain_index*100000 + scenario_index*100 + trajectory_index`. Generator version, config, rule/evidence versions, provenance, and checksums are stored for each record. Regenerating a manifest with the same seed/config yields byte-equivalent semantic content.

`simulators/trajectory.py` stores initial state, plan, dependencies, certificates, ordered events, snapshots, deltas, and lifecycle transitions. It covers state change/expiry, sensor/evidence conflict, rule supersession, confirmation expiry, resource version changes, and hard blockers, with duplicate, delayed, out-of-order, cascade, and noise cases. `replay_scenario` reconstructs every snapshot without runtime access.

The oracle is a finite-state closure and repair model, not a call to the proposed engine. Any future oracle change requires a new benchmark version and checksum manifest.
