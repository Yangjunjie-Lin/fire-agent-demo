# Dependency Compiler

The canonical compiler consumes normalized Action Catalog, selected plan, authoritative rules, verified evidence, dynamic-state snapshots, preconditions, HITL confirmations, resource versions, ESCP obligations, and release policy. Extractors never infer dependencies from unconstrained natural language.

Compilation distinguishes retrieved evidence from verified support, source confidence from authority, prior versions from current validity, and missing dependencies from invalid dependencies. Missing values remain `UNKNOWN` or incomplete; they are never silently promoted to `VALID` or collapsed to `INVALID`.

The completeness report records expected/compiled/missing critical dependencies, hard blockers, unresolved, rejected and conflicted candidates, per-action/per-step/per-obligation completeness, reason codes, and a stable hash. Graph construction maps compiled records to nodes, ordinary edges, and logical hyperedges.
