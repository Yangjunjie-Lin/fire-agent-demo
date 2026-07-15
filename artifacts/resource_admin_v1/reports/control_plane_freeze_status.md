# Resource Admin Control Plane v1 — Freeze Status

Status: **Resource Admin Control Plane v1 — Stage Freeze Completed.**

This evidence was generated only after validating clean code commit `eb79b82a3225ddf88ae817526ea8c421db1b8fc7`. The following report-only commit changes only files under `artifacts/resource_admin_v1/reports/`; its exact SHA is supplied in the final handoff because a commit cannot contain its own SHA.

## Freeze identity

| Field | Value |
|---|---|
| Validated source HEAD | `eb79b82a3225ddf88ae817526ea8c421db1b8fc7` |
| Report commit | Generated after validation; exact report-only commit SHA in final handoff |
| Branch | `codex/feat/resource-admin-control-plane-v1` |
| Validated source ahead / behind `origin/main` | `2 / 0` |
| Worktree at validation | clean |
| Validation timestamp | `2026-07-15T19:47:45.7006881+08:00` |
| Python | `3.12.6` |
| Paid API used | false |
| Real-world execution | false |
| Review write config | `allow_review_queue_write=false` |
| Site Schema validation | passed |

## Local validation

| Gate | Result |
|---|---|
| `python -m compileall src scripts tests` | passed |
| `python -m pytest tests/resource_admin -q` | `55 passed` |
| Architecture isolation selection | `10 passed` |
| Review safety selection | `8 passed` |
| Index semantics selection | `8 passed` |
| Graph / 4C / Freeze selection | `7 passed` |
| Full pytest | `945 passed, 8 skipped` |
| All CLI subcommands smoke | passed |
| Control-plane Schema validation | passed for asset, relation, graph, dashboard, quality report, Bundle diff, index manifest, and experiment lineage |
| Offline site export | passed; 22 files; no CDN/runtime fetch |
| Main Pipeline regression | passed |

The eight full-suite skips are pre-existing conditional skips: two interop freeze preconditions and six Windows symbolic-link capability checks. Resource Admin's own symbolic-link path-security test ran and passed.

## Projection fingerprints

| Field | Value |
|---|---|
| Build ID | `build:1218045d635617ab3179d3c4` |
| Source tree SHA | `1218045d635617ab3179d3c40a48b4551829dd696b5068fb812f070ee565f019` |
| Resource Admin Index SHA | `6391d4f633f2231449bf48be93bd3b3199ae2f7e7b0a7c58f98c4e8195ab08b5` |
| Asset / relation / issue counts | `3332 / 8787 / 1672` |
| Consecutive deterministic rebuilds | same source SHA and same Index SHA |

## Graph SHAs by independently generated view

| View | Canonical SHA-256 |
|---|---|
| all | `b5a3afdb3478be0bc9020285d8e9eca86d38ccfbec18ce248e3dac6b2a8cad66` |
| lineage | `2d51fb2c2565ec9dd1a60f60df148f87567bbc389695a6f9bbe5e616868f5180` |
| rule-evidence | `d4136a2423e05cf8bd7ed51b3c43dc036b7ef2075edbbf92a14107de577a1e9c` |
| review | `22d9caa08a763eaec9b4c2101aa4fe3e77535a382500020b924a5ac5250462f6` |
| experiment | `5884f26a960edb396c6667ddec43e417e41e1174fef3a914bfcd7c570f6a98d4` |
| quality | `cb6aa703429e6e0197abcf04129fdc2b37cc16f730fb96cbefb8ba2b011538e5` |
| bundle: default | `bf3ddf9584235e0b09048c547f42f991b0a0e8d7cfccd1c9d76af48b48aa577a` |
| bundle: formal reviewed | `d47864bbb72d3ba5357bfd2759e231072fcafdbed861ffc35ee1c41b12e8d784` |

## Pipeline boundary

The deterministic main Pipeline smoke returned `status=ok`, `stage_contract_status=passed`, `real_world_execution_allowed=false`, `llm_call_count=0`, `provider_llm_call_count=0`, `processed_assets_modified=false`, and no `resource_admin` entry in the Pipeline trace.

## Remote CI

Remote CI was **not run for the local unpushed validated/report commits**. The workflow now includes compileall, focused Resource Admin tests, architecture isolation, full pytest, control-plane validation, offline site export, and an external-network dependency scan. The local environment did not provide `gh`, and the public Actions lookup did not expose a verifiable run for this branch. No remote-CI-passed claim is made; CI must be green before merge.

## Invariants

- Resource files remain authoritative.
- SQLite is rebuildable.
- Graph data is a validated projection.
- Review writes require config permission and explicit apply.
- Review writes are path-restricted and rollback-safe.
- Resource Bundle controls runtime membership.
- Git and SHA control reproducibility.
- Resource Admin never calls an LLM.
- The online Agent Pipeline remains unchanged.
- Real-world execution remains prohibited.
