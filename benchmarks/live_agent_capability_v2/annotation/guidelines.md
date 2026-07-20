# Annotation Guidelines

This dataset is a research protocol scaffold. It does not yet contain expert Gold.

Two annotators independently label every calibration and held-out case before seeing any Agent prediction. Labels cover mandatory and prohibited actions, risk level, HITL state, release state, required evidence, and a continuous briefing-quality score. Annotators record guideline version, timestamp, and a de-identified background category.

Synthetic labels are permitted only in the development split and must use `synthetic_development`. Held-out labels require two independent annotations and adjudication before their status can become `expert_adjudicated`.

Agent-visible payloads are confined to `agent_input`. Gold, expected output, rubric text, split identity, and Judge scores must never be copied into that object.

Agreement is reported with Cohen's kappa or Krippendorff's alpha for categorical action/release labels and ICC or a declared weighted agreement statistic for continuous scores. Disagreements are retained in the adjudication log.
