# Dependency Extractor Catalog v1

All extractors implement deterministic `extract(ExtractionContext)` and are
registered exactly once in `dependency/extractors/__init__.py`. Version 1.0.0
extractors emit candidates only; none approves a dependency.

| Extractor | Structured source | Output types and relations | Missing/unsafe behavior |
| --- | --- | --- | --- |
| `ActionCatalogExtractor` | normalized action catalog and decision envelope | `AUTHORITY/RESOURCE REQUIRES`, forbidden `PRECONDITION BLOCKS`, mandatory/blocked `RELEASE_OBLIGATION` | catalog-external references rejected during normalization; blocked/forbidden facts remain blockers |
| `PreconditionsExtractor` | catalog preconditions and explicit state binding | `PRECONDITION REQUIRES`; `STATE SATISFIES` | unsatisfied/unknown hard conditions are not promoted; no semantic state inference |
| `ESCPSupportExtractor` | Prompt 3 explicit `PlanDependency` records | preserves typed relation/status/version/provenance | maps only existing explicit support; does not rerun ESCP or infer new support |
| `RuleRegistryExtractor` | reviewed rule registry relations | `RULE SUPPORTS/REQUIRES/BLOCKS/CONTRADICTS` | unreviewed, missing-version or conflicted records remain review/conflict; selected explicit ESCP bindings are not duplicated |
| `EvidenceRegistryExtractor` | reviewed evidence and explicit action relation | `EVIDENCE SUPPORTS/BLOCKS/CONTRADICTS` | retrieval alone emits no support; entailment, review, source and version are retained |
| `StateSnapshotExtractor` | snapshot/state registry explicit action relation | `STATE SUPPORTS/SATISFIES/BLOCKS/CONTRADICTS` | unrelated state is ignored; stale, unknown, conflicting or snapshot-mismatched state cannot become valid support |
| `HITLExtractor` | requirement plus matching receipt | `CONFIRMATION CONFIRMS` | required/requested/pending/rejected/expired/unavailable are distinct; requirement is never treated as confirmation |
| `ResourceVersionExtractor` | policy/rule/evidence/catalog/verifier bundle versions and hashes | `RESOURCE` or `AUTHORITY REQUIRES` certificate | absent versions are explicit; no version is invented from current time or memory identity |
| `ReleasePolicyExtractor` | existing Final Gate release-policy projection | `RELEASE_OBLIGATION REQUIRES/BLOCKS` certificate | emits nothing without a versioned existing policy; never creates release policy or overrides deny |
| `PlanStructureExtractor` | immutable `PlanVersion` predecessor/dependency step IDs | `PRECONDITION DEPENDS_ON` action | missing predecessor, wrong scope and cycles are rejected by existing plan/ACTAH validators; no reordering |

## Shared extraction rules

`extractors/common.py:make_candidate` records source contract, source record ID,
canonical source hash, extractor name/version, trace/run provenance, explicit
authority and UTC interval. IDs are deterministic and do not use Python memory
addresses. An invalid source timestamp is preserved as a warning and becomes
unknown temporal validity during validation.

An extractor is allowed to emit `UNKNOWN`, `CONFLICTED`, `INVALID` or a review
candidate. Emission means “auditable relationship candidate,” not “approved
support.” Only schema-valid, non-rejected candidates become canonical
`PlanDependency` records, and downstream Safety/HITL/Final Gate authorities
remain decisive.

## Duplicate prevention boundary

Registry extractors omit a relation already represented by the selected ESCP
explicit binding. The Prompt 3 relation remains a source record for
`ESCPSupportExtractor`. Additional registry versions, conflicts and relations
remain separate candidates. Final exact deduplication is centralized in
`deduplication.py`; extractors do not own an alternative dedup policy.

## Coverage evidence

`test_dependency_compiler_evaluation.py` combines the Prompt 3 closure, 20
formal gold cases and 10 curated fire cases and asserts that every registered
extractor produces at least one real candidate. It also scans the package for
model transports and future invalidation/repair event names.
