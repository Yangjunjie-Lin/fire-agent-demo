# Dependency Mapping Manifest v1

Prompt 3 compiles explicit current-run relations only. `NONE`, `AND` and `NOT`
are mapped only where the current structure explicitly states a single relation,
all requirements, or a blocker. OR/THRESHOLD inference and transitive closure
are `DEFERRED_TO_PROMPT_5`.

| Source capability | Source path/function | Target type | Relation/operator | Authority | Freshness/provenance | Missing-data behavior |
| --- | --- | --- | --- | --- | --- | --- |
| rule support | `escp/support_paths.py:build_support` | `RULE` | `SUPPORTS` or `CONTRADICTS`; `NONE` | ESCP support binding plus rule authority | effective times/source version; source record hash | `UNKNOWN`, never invented |
| evidence support | `build_support.evidence_supports` and explicit incident facts | `EVIDENCE` | `SUPPORTS` or `CONTRADICTS`; `NONE` | ESCP entailment/evidence registry | document/version/review/provenance hash | unsupported/rejected is `INVALID` |
| state support | `build_support.state_supports` | `STATE` | `SUPPORTS`/`CONTRADICTS`; `NONE` | Context state plus ESCP verifier | snapshot, observed/valid times, source version | stale=`INVALID`, conflict=`CONFLICTED`, missing=`UNKNOWN` |
| action precondition | catalog plus `precondition_checks` | `PRECONDITION` | `REQUIRES`; explicit multi-member `AND` | ESCP verifier | snapshot and source hashes | false=`INVALID`, absent result=`UNKNOWN` |
| plan ordering | candidate plan `dependencies` | `PRECONDITION` | `DEPENDS_ON`; explicit multi-member `AND` | ESCP candidate plan | plan/step lineage | unknown/cycle rejected |
| human confirmation | Safety requirements plus HITL receipt/tasks | `CONFIRMATION` | `CONFIRMS` or `REQUIRES`; `NONE` | HITL | receipt/source version | pending/missing=`UNKNOWN`, rejected=`INVALID` |
| resource bundle | explicit runtime resource version | `RESOURCE` | `REQUIRES`; `NONE` | resource manifest | version and snapshot | missing version is critical `UNKNOWN` |
| authority versions | catalog hash and ESCP/Safety/HITL/Final versions | `AUTHORITY` | `REQUIRES`; explicit `AND` | originating authority | version and normalized artifact hash | missing version is critical `UNKNOWN` |
| release conditions | existing ESCP/Safety/HITL/Final fields | `RELEASE_OBLIGATION` | positive `AND`; explicit blockers `NOT/BLOCKS` | existing authority chain | final/verifier versions | absent=`UNKNOWN`, explicit deny=`INVALID` |

## Completeness report

Each plan produces `DependencyCompilationReport` with expected/compiled/missing
categories, critical missing IDs, warnings, errors and a stable report hash.

- `COMPLETE`: all known explicit critical relations mapped. Explicit failure may
  still make a certificate invalid.
- `PARTIAL`: mapped, but legacy/noncritical version detail is incomplete.
- `INCOMPLETE`: a critical category, source record, support, receipt or authority
  version is unknown.
- `INVALID`: normalization or group/scope validation failed.

`COMPLETE` means mapping completeness for the current snapshot, not transitive
dependency completeness and not Critical Dependency Recall evidence.
