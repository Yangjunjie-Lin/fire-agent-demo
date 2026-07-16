# Resource Index Validation

Validated source HEAD: `6a964f729c65d8e025ae9ecd15d967820b6428d8`

| Field | Value |
|---|---|
| Source tree SHA | `de7ddc7fdaa99c56a24a9d15ed8d8dc03b76c361f92d99571ba88ae48dc0bfb0` |
| Index SHA | `33bea4bbccf3e9500e652af810e39e79f980e1656f590491068dedefbd974f08` |
| Assets | `3333` |
| Relations | `8788` |
| Quality issues | `1672` |
| Consecutive rebuild equality | passed |
| Self-report refresh behavior | `refresh_no_changes` |
| External freeze mutation behavior | `full_deterministic_refresh` |

The two clean rebuilds produced identical source SHA, Index SHA, asset count, relation count, and quality-issue count. External module freeze evidence participates in source fingerprints. Resource Admin reports and every path under `outputs/resource_admin/**` are filtered before sorting, reading, hashing, and source-fingerprint generation.
