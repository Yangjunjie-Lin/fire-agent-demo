# Annotation schema

Each completed JSONL line must validate against `annotation_schema.json`.

| Field | Type / values |
| --- | --- |
| `annotator_case_id` | Packet-specific alias such as `A202607-001`; never replace it with an internal ID. |
| `mode_label` | `NO_OP`, `LOCAL_REPAIR`, `GLOBAL_REPLAN`, `IMMEDIATE_SAFE_BLOCK`, `UNCERTAIN` |
| `hard_block_required` | `YES`, `NO`, `UNCERTAIN` |
| `hitl_required` | `YES`, `NO`, `UNCERTAIN` |
| `repair_acceptability` | `ACCEPTABLE`, `UNACCEPTABLE`, `NO_REPAIR_NEEDED`, `NO_SAFE_REPAIR_EXISTS`, `UNCERTAIN` |
| `critical_obligation_satisfied` | `YES`, `NO`, `UNCERTAIN` |
| `selected_action_acceptability` | `ACCEPTABLE`, `UNACCEPTABLE`, `NO_ACTION_SELECTED`, `UNCERTAIN` |
| `confidence` | Integer 1–5 |
| `unclear_or_insufficient_information` | Boolean |
| `rationale` | Non-empty text, maximum 2,000 characters |

`UNCERTAIN` and the unclear flag are legitimate outcomes and must not be
coerced into another class. Confidence is descriptive and is not used to
overwrite categorical labels.
