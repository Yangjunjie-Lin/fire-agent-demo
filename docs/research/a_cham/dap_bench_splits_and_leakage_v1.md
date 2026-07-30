# Splits and Leakage v1

All eight trajectories of a base scenario share one split. The deterministic 100-scenario schedule is train 35%, development 10%, unseen topology 10%, unseen event combination 10%, unseen rule version 7%, cross-domain 8%, and hidden final 20%.

Unseen topology changes action/dependency structure and canonical topology fingerprints. Unseen event-combination records use an isolated combination signature and longer ordered trajectories. Unseen rule-version cases use new rule content/version semantics, not an identifier-only rename. Cross-domain evaluation rotates the held-out domain. Hidden labels are stored under the gold directory and are never loaded by the runner.

`splits/leakage.py` checks instance/scenario/trajectory IDs, exact and near duplicates, topology, rule versions, event combinations, evidence/source/state overlap, gold labels, and prediction/gold path overlap. The release audit requires hidden contamination 0 and exact duplicate contamination 0. Leakage is reported, not repaired by deleting cases.
