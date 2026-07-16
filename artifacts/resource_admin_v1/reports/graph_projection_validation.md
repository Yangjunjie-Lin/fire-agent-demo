# Graph Projection Validation

Validated source HEAD: `6a964f729c65d8e025ae9ecd15d967820b6428d8`

- All, lineage, rule-evidence, review, experiment, quality, and per-Bundle graph payloads were independently generated and Schema-validated.
- Site export produced 22 offline files with no CDN, runtime fetch, API key, telemetry, or external network request.
- Self-generated Resource Admin reports and outputs produced no graph nodes or relations.
- A self-report mutation preserved all graph SHAs.
- An external freeze-report mutation changed the all and experiment graph SHAs as expected.
- Strong freeze relations require explicit Bundle IDs, Bundle SHAs, or Run IDs; free text never creates a strong edge.

| View | Canonical SHA-256 |
|---|---|
| all | `afe485f2f4b7940ec145fe0e41e8d8440cb6c2778f133147382825e676114f6c` |
| lineage | `e625c57b9a840c5af906a67ea98e11f6321abac9ee24cbe1cd0e5181b6986daf` |
| rule-evidence | `e4897f76c268f142c34c1bad5161bf1c9bb0f4ada5078ea900d3dc939e7cf9c0` |
| review | `b556d8f7134ff78dd03d33cda607e04e83341a1ecc99b9280aaf141a1016945f` |
| experiment | `39c8b50dbe922d4eae23529b34ba597594ec65ca230106aab583ccff38142cd5` |
| quality | `b221b2d7d69cfc8b24cbaa8d47cfb8ce5ccccf73474a530b11e3d04a239142f4` |
| bundle: default | `827c5a74f0537bdfce81cb5ca92233055dbe75cb964a1ea9a03a6a3e1c3b8a96` |
| bundle: formal reviewed | `caf5e31ee7c714e3856078f27924aa277d9f561aea4642853bec988b4b105a00` |
