# Resource Index Validation

Two consecutive full rebuilds over the same authoritative state produced the same source tree SHA and index SHA.

| Metric | Value |
| --- | ---: |
| Assets | 2,616 |
| Relations | 8,432 |
| Bundles | 2 |
| Reviews | 0 (configured queue absent; warning emitted) |
| Manifest-backed experiments | 23 |
| Quality issues | 1,294 |
| Duplicate asset/rule/chunk/triple IDs | 0 |
| Dangling triple source | 0 |
| Source tree SHA | `b63e2e6e1e121d461b904173ef72b374122f5d2df3203caa20c50efc651e2484` |
| Index SHA, rebuild 1 | `25614e07e2f9867659f126ed88c4d001d1c5a2cef523df1687ec13fc9764d58d` |
| Index SHA, rebuild 2 | `25614e07e2f9867659f126ed88c4d001d1c5a2cef523df1687ec13fc9764d58d` |

The development Bundle is valid for development and formally ineligible. The formal Bundle validation failure remains visible and is not presented as success. SQLite can be deleted and rebuilt; it is not authoritative.
