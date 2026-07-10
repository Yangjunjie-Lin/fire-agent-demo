# FireAgent-Bench v1 Backlog

Tracked follow-up work after P0.2 engineering cleanup. Items here are **not**
deployment blockers for the offline benchmark framework itself; they describe
dataset, protocol, and upstream-pipeline gaps that should not be over-claimed in
stage reports.

| ID | Priority | Status | Topic |
|----|----------|--------|-------|
| FB-BACKLOG-001 | P0 | open | Expert-labeled seed set |
| FB-BACKLOG-002 | P0 | partial | Re-executed causal ablation (layers skip with call_count=0; semantic_adapter still not_supported) |
| FB-BACKLOG-003 | P1 | resolved (public split) | Action support coverage |
| FB-BACKLOG-004 | P1 | resolved | Composer native citation (Track A); provenance adapter in production Composer |
| FB-BACKLOG-005 | P2 | resolved (known recurrence) | Recurring unmapped taxonomy values |
| FB-BACKLOG-006 | P3 | documented | Latency comparability |
| FB-BACKLOG-007 | P2 | documented | Ablation score sensitivity on sparse labels |

Latest local test status: [test_status.md](test_status.md).

---

## FB-BACKLOG-001 — Expert-labeled seed set

**Status:** open  
**Priority:** P0  
**Scope:** dataset / annotation

The current public split is legacy-converted and small (12 E2E cases). Risk,
action, and evidence gold labels are sparse. This limits interpretation of raw
and label-aware scores as whole-system accuracy.

**Next step:** Build an independently adjudicated expert-labeled seed set with
documented annotator policy, inter-annotator agreement, and a frozen private
evaluation split. Do not synthesize expert labels from legacy outputs.

**Out of v1 scope:** Changing current public-split gold labels in place.

---

## FB-BACKLOG-002 — Re-executed causal ablation

**Status:** open  
**Priority:** P0  
**Scope:** evaluation protocol

Current ablations are diagnostic trace-intervention ablations. They edit a
completed full-system trace and propagate dependent field degradation. They are
useful for contract sensitivity and safety-boundary checks, but they are **not**
independently re-executed causal estimates.

**Next step:** Add a separately versioned causal-ablation protocol that disables
modules in the live runner and re-executes the pipeline end-to-end.

**Out of v1 scope:** Re-labeling current trace-intervention numbers as causal
contributions.

---

## FB-BACKLOG-003 — Action support coverage

**Status:** resolved on current public split (2026-07-09)  
**Priority:** P1  
**Scope:** benchmark export / support_binding  
**Linked signal:** `evidence_asset_validation.json` → `action_support_coverage`

Some canonical candidate actions still lacked explicit rule, evidence, or
dynamic-state support references after conservative support binding. On the
legacy-converted public split this was expected because upstream Agent Brain
outputs rarely attach layer supports.

**Resolved for public split:** `refresh_dynamic_state` now binds to stale
dynamic states via `dynamic_state_layer.stale_state_refresh`. Current public
mock run reports `action_support_coverage = 1.0`.

**Remaining risk:** New action families on future splits may still surface
unsupported actions. Re-check when FB-BACKLOG-001 lands.

---

## FB-BACKLOG-004 — Composer citation export

**Status:** resolved  
**Priority:** P1  
**Scope:** upstream `response_composer` / Track A citation fields

Composer now emits provenance-preserving native citations when evidence is
available. The benchmark exporter preserves Composer output and does not
synthesize citations. Interop Track A carries `final_response.citations` from
native predictions.

**Remaining:** Expert review of citation relevance; public-split citation
density may still be low when retrieval returns empty sets.

**Out of v1 scope:** Injecting citations inside the benchmark exporter.

---

## FB-BACKLOG-005 — Recurring unmapped taxonomy values

**Status:** resolved for known public-split recurrence (2026-07-09)  
**Priority:** P2  
**Scope:** `taxonomy.py` / SAFE-Router export

Legacy router signals outside the v1 controlled vocabulary are retained in
`diagnostics.unmapped_fields` instead of being silently dropped.

**Resolved:** `bypass_active_context` → `bypass_request`. Current public mock
run reports `taxonomy_consistency_rate = 1.0` with no actionable unmapped
fields.

**Next step:** Review any newly observed unmapped values on future splits and
add reviewed aliases or document intentional non-canonical retention.

---

## FB-BACKLOG-006 — Latency comparability

**Status:** documented  
**Priority:** P3  
**Scope:** reporting only

Observed latency in committed mock results is environment-specific (local Windows
offline run). It should not be compared across hardware or treated as a
deployment SLA.

**Next step:** When publishing latency claims, record hardware, Python version,
case cohort, and repeat-run statistics in a controlled benchmark harness.

**No code change required for v1 framework stability.**

---

## FB-BACKLOG-007 — Ablation score sensitivity on sparse labels

**Status:** documented  
**Priority:** P2  
**Scope:** interpretation / reporting

On the current legacy-converted public split, `no_4a` / `no_4b` / `no_4c`
trace-intervention ablations may show `score_drop_vs_full_system = 0` even when
`intervention_diagnostics_summary` reports removed supports. This happens when
the intervention does not change dimensions that are both scored and labeled on
the sparse public split.

**Interpretation rule:** Use `intervention_diagnostics_summary` for contract
sensitivity; do not treat zero score drop as proof that a module is unused.

**Next step:** Re-evaluate ablation sensitivity on FB-BACKLOG-001 expert-labeled
data with denser risk/action/evidence gold labels.
