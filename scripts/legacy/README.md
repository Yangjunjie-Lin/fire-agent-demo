# Legacy Scripts

This directory is reserved for historical script entrypoints that are no longer part of the recommended invocation path.

In Phase 6.5, the existing root-level numbered scripts and `scripts/demo/` files were intentionally left in place because they are still referenced by compatibility tests, historical docs, or module-level regression workflows. Root-level numbered scripts are already marked as deprecated compatibility wrappers.

| Script / Group | Previous Location | Reason Archived or Marked Legacy | Current Replacement |
| --- | --- | --- | --- |
| Root numbered wrappers | `scripts/00_*.py`, `scripts/10_*.py` ... | Kept in place as compatibility wrappers; not recommended for new docs | `scripts/smoke/`, `scripts/integration/`, `scripts/full_system/` |
| Early module demos | `scripts/demo/10_*.py` ... `scripts/demo/31_*.py` | Kept in place for module-level regression and traceability | `scripts/smoke/` for bounded smoke invocation |
| Evaluation demo scripts | `scripts/demo/34_*.py` ... `scripts/demo/37_*.py` | Kept as historical deterministic demo entrypoints; current admin path is preview-only | `scripts/smoke/05_smoke_evaluation_preview.py`, `scripts/integration/05_evaluation_to_versioned_summary.py` |
| Integrated walkthrough demo | `scripts/demo/40_demo_integrated_prototype_walkthrough.py` | Kept as the online incident flow implementation used by admin facade | `scripts/admin/01_admin_control_panel_v2.py --full-system-walkthrough` |

For current usage, start from [../README.md](../README.md).

