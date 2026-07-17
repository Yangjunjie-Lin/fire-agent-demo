Status: historical_pre_commit_local_validation

This document records the dirty working tree before the integration commit was
created. It is not the current remote branch status and must not be used as
evidence for the committed HEAD.

```text
tested_source_commit = integration base
working_tree_state = dirty
current_remote_head_verified = false
```

# Pre-commit local integration readiness

Local readiness status: `ready_for_review_on_dirty_tree`.

The local tree is based on the latest fetched `origin/develop`, has no
unresolved merge entries, passes `git diff --check`, preserves the completion
feature delta without importing duplicate history, and has a current local
JUnit plus validated dirty-tree manifest.

The active authority path is:

```text
4A / 4B / 4C
-> Rule-Evidence-State Fusion / Evidence Registry
-> constrained Agent Brain
-> ESCP candidate planning, scoring, verification, revision, merge
-> deterministic Safety Checker
-> HITL Gate
-> deterministic Composer
-> fail-closed Final Gate
```

`fire_agent_demo.agent.escp` is the sole business implementation.
`fire_agent_demo.agent.espc` is a forwarding compatibility package only.
No active new code depends on the legacy spelling.

This report does not authorize a remote update. The branch has not been
pushed, no PR has been created, and no remote workflow has run. Full 42 x 300,
formal annotation, real provider evaluation, external holdout, cross-domain,
multi-model, and clean frozen release work remain outside the evidence
available in this local integration.

`formal_eligibility=false` and `paper_eligible=false`.
