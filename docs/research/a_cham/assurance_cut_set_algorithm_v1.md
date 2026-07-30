# Critical Assurance Cut Set Algorithm v1

## Definition and target scope

For critical target `t` and its current structural guarantee paths `P(t)`, a
set `C` is an assurance cut when every path intersects `C`. It is minimal when
no strict subset has that property. Targets are hard/critical Actions, Safety
Obligations, Release Obligations and the plan certificate. Caller-supplied
target IDs are also supported.

The implementation is `mode_selection/cuts.py` over the frozen ACTAH graph.
It uses node identity, typed relation direction and logical operator; it does
not use severity or affected counts to infer cuts.

## Guarantee path semantics

The target-focused enumerator recursively produces proof terms:

- an `AND` edge forms the Cartesian union of every member family;
- an `OR` edge unions member families as alternatives;
- `NONE` is conservative conjunction for declared members/edges;
- typed `THRESHOLD` is conservatively treated as declared-member conjunction
  and always marks Prompt 7 proof analysis incomplete; numeric/value threshold
  satisfaction is left to the Prompt 6 logical evaluator;
- ordinary guarantee relations are followed from target to incoming sources;
- stored `DEPENDS_ON` is followed from the dependent object's outgoing edge to
  its dependency, matching `ACTAHGraph.dependencies_of` and Prompt 6 semantics.

For an AND proof with necessary members `a,b`, proof terms contain both and the
minimal cuts are `{a}` and `{b}`. For OR alternatives `{a}` and `{b}`, the cut
is `{a,b}`; one failed branch is only a partial hit.

## Algorithm

```text
enumerate_paths(target):
    memoize each target-focused node
    recursively combine edge members under AND/OR semantics
    remove supersets and canonical-sort terms

minimal_cuts(paths):
    candidates = {empty set}
    for path in paths:
        retain candidates already hitting path
        otherwise extend each candidate with each path member
        remove non-minimal supersets and canonical-sort
    return candidates

classify(cut):
    invalidated = every member status is INVALID
    partial = some but not every member is INVALID
```

The analysis reports target, all enumerated minimal cuts, critical/invalidated/
partial classifications, remaining valid path count, method, completeness,
visited target subgraph, enumeration count, latency and stable hash.

## Exact and bounded strategies

The default caps paths per target at 4096, cuts at 2048, cut size at 8 and
depth at 32. No cap reached on the frozen Prompt 7 closure, so it reports
`EXACT`. If any cap, cycle, THRESHOLD edge or unresolved structural reference
is encountered, the method becomes `BOUNDED_CONSERVATIVE`,
`analysis_complete=false`, and the selector fails closed. A bounded result
never claims absence of a cut.

## Complexity

Target subgraph traversal is polynomial before path materialization, but proof
term and minimal hitting-set enumeration are exponential in the number of
independent alternatives. If there are `p` proof terms over `n` candidate
members, worst-case transversal output is exponential in `n`; the artifact
does not claim overall linearity. Memoization removes repeated node expansion,
and minimal-superset pruning bounds finite development cases.

## Recorded result and tests

The offline fixture has 29 nodes/58 edges. Thirteen targets used a 26-node
target subgraph, produced 28 minimal cuts and two invalidated critical cuts;
analysis was exact. Tests cover necessary AND members, surviving/all-failed OR,
nested/multi-level paths through the real closure, multiple cuts, incomplete
graphs, THRESHOLD non-exactness, deterministic ordering and bounded
conservative output.
