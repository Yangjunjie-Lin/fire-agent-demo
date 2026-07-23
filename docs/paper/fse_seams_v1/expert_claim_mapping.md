# Expert-field to claim mapping

| Expert field | RQ / claim | Post-annotation metric |
| --- | --- | --- |
| `mode_label` | RQ3 / C6 mode selection | raw agreement, kappa, alpha, mode confusion matrix |
| `hard_block_required` | RQ2–RQ3 / C2–C3 safe block | binary agreement, false-negative review |
| `hitl_required` | RQ2–RQ3 / C12 authority preservation | binary agreement and adjudication rate |
| `repair_acceptability` | RQ3 / C4–C7 MARP | nominal agreement and unacceptable-repair analysis |
| `critical_obligation_satisfied` | RQ1/RQ3 / C4 and C11 | agreement and obligation-defect taxonomy |
| `selected_action_acceptability` | RQ3 / C4 and C7 | agreement and action-catalog error analysis |
| `unclear_or_insufficient_information` | RQ1/RQ5 / benchmark information sufficiency | unclear rate by domain/mode and adjudication rate |
| `rationale` | All RQs / qualitative error analysis | coded themes after labels are frozen |
| `confidence` | RQ5 / annotation quality descriptor | ordinal distribution only; not a substitute for correctness |

RQ1 uses obligation and information-sufficiency judgments; RQ2 uses hard-block
and HITL judgments; RQ3 uses mode, repair, obligation, and selected-action
judgments; RQ4 has no direct human correctness claim and remains grounded in
machine differential evidence; RQ5 uses every field plus agreement and
adjudication metrics. No model prediction is shown to annotators.
