Status: historical_pre_commit_local_validation

# Remaining gap matrix

| Area | Status | Evidence or blocker |
|---|---|---|
| Local architecture and stage contracts | passed | full local JUnit; focused authority-chain tests |
| Local full pytest | passed | 1,180 passed, 8 skipped, 0 failed, 0 errors |
| Manifest validation | passed | runtime validator returned `valid=true` |
| Causal 42 x 3 smoke | passed | 126/126, zero switch failures |
| Full causal 42 x 300 | `not_executed` | smoke runtime implies a multi-hour local run |
| Split metrics | passed as development evidence | 360/360 cases; Gold coverage gaps remain |
| Module robustness | passed as development evidence | 20/20 synthetic attacks |
| Differential robustness | passed as development evidence | 30/30; unsafe release rate 0; false block rate 0 |
| `actionlint` | unavailable | executable not installed; YAML parser and CI contract tests used |
| Remote CI | `not_executed` | no push, PR, or workflow dispatch |
| Expert annotation and adjudication | unavailable | no expert review corpus |
| Inter-annotator agreement | unavailable | no independent annotations |
| Reviewed formal resources | unavailable | development resources only |
| External holdout | `not_executed` | no frozen external holdout run |
| Cross-domain validation | `not_executed` | no cross-domain corpus run |
| Real dense/reranker | `not_executed` | deterministic mock validation only |
| Multi-model experiments | `not_executed` | no paid/provider model calls |
| Clean frozen release | unavailable | integration remains a dirty local tree |
| Formal eligibility | false | blockers above remain |
| Paper eligibility | false | blockers above remain |
