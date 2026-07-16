# Self-Reference Exclusion Validation

Validated source HEAD: `6a964f729c65d8e025ae9ecd15d967820b6428d8`

| Assertion | Result |
|---|---|
| Resource Admin reports excluded | true |
| `outputs/resource_admin` excluded | true |
| Self-report modification changes source SHA | false |
| Self-report modification changes Index SHA | false |
| Self-report modification changes Graph SHA | false |
| External freeze report modification changes source SHA | true |
| External FreezeSnapshot indexing | true |
| External freeze `FREEZES` lineage | true for explicit Bundle and Run IDs |

The shared path policy resolves both candidate paths and generated roots before using `Path.relative_to()`. It excludes `artifacts/resource_admin_v1/reports/**` and `outputs/resource_admin/**` without excluding other artifact modules, `outputs/freeze_*/**`, or `outputs/resource_experiments/**`.

The clean-repository mutation check returned `build_mode=refresh_no_changes` and preserved source SHA `de7ddc7fdaa99c56a24a9d15ed8d8dc03b76c361f92d99571ba88ae48dc0bfb0`, Index SHA `33bea4bbccf3e9500e652af810e39e79f980e1656f590491068dedefbd974f08`, and all eight graph SHAs.
