# DAP-Bench Data Card v1

**Motivation and intended use.** Evaluate dynamic assurance planning and certificate lifecycle behavior offline. The benchmark is not a deployment controller and is out of scope for real-world autonomous emergency action.

**Domains and sources.** Fire Emergency Response, Industrial Incident Response, and Data Center Fault Response. Formal records are generated from a finite semantic model, simulation records are replayable event trajectories, and curated records are domain templates awaiting independent expert review.

**Scale.** 2,400 trajectories (1,200 formal, 1,080 simulation, 120 curated), 100 base scenarios per domain, 20% hidden final, and 47% generated adversarial/boundary cases. Counts and checksums are in the v1 manifest.

**Licensing/privacy.** Data is synthetic or derived structured material, CC-BY-4.0-derived-synthetic, with no personal data. Source references, generator/annotation versions, rule/evidence/simulator versions, and checksums are retained.

**Biases and limitations.** Finite domain vocabulary, deterministic offline model adapters, pending expert agreement, and no claim of complete real emergency coverage. Curated templates are not reported as expert agreement until the protocol is completed.

**Safety and maintenance.** Gold is evaluator-only; runtime execution and persistence are disabled. New labels/configs require a new benchmark version and immutable checksum manifest.
