# Selective Re-verification

The semantic diff covers action parameters, plan-step identity and ordering, predecessor/successor context, dependency structure/status/version/time, snapshot compatibility, policy and resource bundles, verifier versions, action-catalog version, HITL scope, authority, and certificate validity.

The re-verification closure is the union of graph changes and invalidation impact, expanded through dependency closure. Reuse is allowed only after all 22 frozen checks pass. Same-plan unchanged certificates may remain active; a new PlanVersion may reuse proof fragments but receives fresh derived certificate IDs. Revoked sources are never reused.

Every incremental run invokes an independent full oracle. Exact multidimensional agreement covers action, obligation and dependency verdicts, ESCP, Safety, HITL, Final Gate, release eligibility, and certificate validity. Any mismatch is invalid for transition acceptance and fails closed.
