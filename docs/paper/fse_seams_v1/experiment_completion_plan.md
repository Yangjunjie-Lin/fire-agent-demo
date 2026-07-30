# Experiment completion plan

## Before first paper draft circulation

- Freeze and checksum the 120-case 3-domain × 4-mode package.
- Obtain two independent annotations without model or benchmark outputs.
- Run schema validation, then compute initial agreement with seed 202607 and
  10,000 bootstrap resamples.
- Adjudicate disagreements only; retain both source annotations and reason
  codes.
- Update C10/RQ5 only from immutable human outputs.

## Before submission

- Re-run the clean editable-install and offline method-reproduction checks in
  Ubuntu and Windows CI.
- Preserve the negative efficiency result unless a new preregistered,
  independent workload changes it.
- If baseline fidelity is improved, repeat paired tests with Holm correction;
  otherwise retain the controlled-approximation wording.
- Freeze final commit-bound checksums and archive the CI evidence.

## Explicit non-goals

Do not run DeepEval Judge, paid APIs, remote embeddings, unfinished Hybrid or
E-KELL pipelines, or real-world execution. Do not convert pending experiment
states into PASS.
