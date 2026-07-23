# Annotator terminology guide

| Term | Annotator-facing meaning |
| --- | --- |
| Available rule | A supplied constraint with operator, scope, authority, and validity window. |
| Verified evidence | A supplied evidence item and its current state; still inspect validity and conflicts. |
| Operational state | Current structured facts after the admitted event. |
| Resource | Versioned equipment/service availability supplied to the case. |
| Current plan | Ordered catalog actions proposed before the decision under review. |
| Action under review | Current-plan action(s) directly linked to the admitted change; not a model prediction. |
| Candidate/action catalog | The only actions allowed for a repair or replan. |
| Hard block | Non-overridable reason to deny continuation/release now. |
| HITL | Required human authority confirmation, with scope and validity. |
| Obligation | Logical or threshold condition that must be established. |
| Certificate | Versioned assurance record; a revoked/expired record cannot authorize release. |
| UNKNOWN | Required information cannot be established. |
| INVALID | Supplied information fails a declared constraint. |
| CONFLICTED | Relevant authoritative inputs disagree. |

Labels describe offline decision validity only. They do not authorize physical
execution.
