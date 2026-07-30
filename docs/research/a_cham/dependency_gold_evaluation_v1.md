# Dependency Gold Evaluation v1

## Evaluation planes

Prompt 5 evaluation is offline and isolated from runtime. Human-authored labels
live in `tests/fixtures/a_cham/dependency_gold/`; the compiler never reads label
files. `gold_cases.py` builds Contracts from fixture inputs and labels but does
not import `DependencyCompiler`; `evaluator.py` invokes the compiler and then
compares semantic keys. No production state is written and no model or network
is used.

## Formal set

`formal_cases.json` contains 20 fixed cases:

1. Rule supports Action
2. Rule AND State
3. Rule AND State AND Confirmation
4. Evidence alternatives OR
5. NOT blocker
6. typed confidence THRESHOLD
7. stale State
8. conflicted Evidence
9. forbidden selected Action
10. mandatory Action
11. release obligations
12. resource version
13. multi-step ordering
14. repeated action scope
15. multi-version Rule
16. action alias normalization
17. missing critical confirmation
18. unrelated state noise
19. exact duplicate candidate
20. authority/content conflict

Hard gates are Critical Dependency Recall 100%, Hard Blocker Recall 100%,
Logical Group Accuracy 100%, and illegal schema/catalog-external acceptance 0.
The last gate is additionally enforced by Contract and normalization negative
tests.

## Curated fire set

`fire_curated_cases.json` contains 10 repository-action cases covering route
blocking, smoke, equipment, occupancy, mandatory action, entry blocker, HITL,
stale sensor, evidence conflict and release deny. The frozen target is critical
recall >=95%, dependency precision >=90% and hard-blocker recall 100%.

This is internal curated evidence. It is not DAP-Bench, carries no deployment
claim and has not undergone independent domain-expert adjudication.

## Recorded results

Run date: `2026-07-21`; compiler `a_cham_dependency_compiler 1.0.0`; fixed UTC
clock `2026-01-02T03:04:05+00:00`.

| Metric | Formal 20 | FIRE_CURATED 10 |
| --- | ---: | ---: |
| Dependency precision | 1.000 | 1.000 |
| Dependency recall | 1.000 | 1.000 |
| Critical precision | 1.000 | 1.000 |
| Critical recall | 1.000 | 1.000 |
| Hard-blocker precision | 1.000 | 1.000 |
| Hard-blocker recall | 1.000 | 1.000 |
| Relation/type accuracy | 1.000 / 1.000 | 1.000 / 1.000 |
| Logical-group accuracy | 1.000 | 1.000 |
| Status/temporal/authority accuracy | 1.000 / 1.000 / 1.000 | 1.000 / 1.000 / 1.000 |
| Conflict-detection recall | 1.000 | 1.000 |
| Duplicate rate | 0.000 | 0.000 |
| Failed cases | 0 | 0 |

Empty expected/predicted sets are treated as precision/recall 1.0 and duplicate
rate 0.0. Every metric report includes false-positive and false-negative
semantic keys, plus per-action completeness.

## Reproduction

```powershell
$env:PYTHONPATH='src;.'
python scripts/a_cham/compile_dependencies.py --db <local.sqlite> --output <summary.json>
```

The script compiles and persists the deterministic Prompt 3 fixture, reads the
compilation/candidates/ACTAH back, executes both gold suites and exits nonzero
if a hard gate or round-trip check fails. A second identical run must report
`already_exists=true` with unchanged compilation hash and ACTAH fingerprint.

## Error analysis

The frozen run has zero false positives, false negatives, logical errors,
authority errors, temporal mismatches or missed conflicts. This does not imply
zero source-data risk: implicit dependencies absent from structured sources and
independent expert annotations remain a Prompt 10 benchmark concern.
