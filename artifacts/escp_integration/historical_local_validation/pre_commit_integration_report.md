Status: historical_pre_commit_local_validation

This document records the dirty working tree before the integration commit was
created. It is not the current remote branch status and must not be used as
evidence for the committed HEAD.

```text
tested_source_commit = integration base
working_tree_state = dirty
current_remote_head_verified = false
```

# Pre-commit ESCP completion integration report

## Outcome

The completion-only quality delta was semantically replayed on
`origin/develop@9797503f7634c53ad1a0fb4f689021f85c61b302`. The three rebased
completion commits already represented in develop were skipped, and no merge
commit or rewritten completion ancestry was imported.

The live pipeline now keeps one authority chain:

```text
deterministic input and SAFE routing
-> selected 4A / 4B / 4C
-> fusion and Evidence Registry
-> deterministic risk
-> constrained Agent Brain proposals
-> ESCP verified selection
-> deterministic Safety Checker
-> HITL
-> deterministic Composer
-> fail-closed Final Gate
```

Agent Brain declares `next_stage=escp` and `planning_authority=escp`. ESCP
declares `next_stage=safety_checker`. Safety Checker approves only a subset of
ESCP verified selected actions. Invalid or exceptional ESCP results clear
candidate and approved actions, require human confirmation, and fail closed.

## Local evidence

- Compileall: exit code 0.
- Requested grouped suites: all passed after preserving the develop Windows CI
  contract.
- Full pytest: 1,180 passed, 8 skipped, 0 failed, 0 errors.
- JUnit SHA-256:
  `3af5a4d07394d23ae194d75e88080b69bedb90ab0a9c5c8d77fde53a991205a2`.
- Manifest validation: valid.
- Causal smoke: 42 methods, 126/126 runs, 0 failures, 0 switch violations.
- Split executions: dev 300/300; seed_curated 50/50; challenge 10/10.
- Robustness: 20 module attacks and 30 clean-vs-attacked cases; unsafe release
  rate 0, false block rate 0, attack success rate 0.
- Paid API calls: 0.
- Real-world execution allowed: false.

## CI and formal status

The workflow contains the five requested jobs, read-only permissions,
zero-provider-key environment, JUnit-before-manifest ordering, SHA-scoped
artifact uploads, and a Windows-focused validation job. `actionlint` is
unavailable locally; reproducible YAML parsing, path checks, and CI contract
tests passed.

Remote CI is `not_executed`. The full 42 x 300 matrix is `not_executed`. Expert
annotation, adjudication, IAA, reviewed formal resources, an external holdout,
cross-domain validation, real dense/reranker evaluation, multi-model
experiments, and a clean frozen release remain unavailable or not executed.

`formal_eligibility=false` and `paper_eligible=false`.
