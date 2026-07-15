# Resource Index Validation

Validated source HEAD: `eb79b82a3225ddf88ae817526ea8c421db1b8fc7`

| Field | Value |
|---|---|
| Source tree SHA | `1218045d635617ab3179d3c40a48b4551829dd696b5068fb812f070ee565f019` |
| Index SHA | `6391d4f633f2231449bf48be93bd3b3199ae2f7e7b0a7c58f98c4e8195ab08b5` |
| Assets | `3332` |
| Relations | `8787` |
| Quality issues | `1672` |
| 4C assets | `12` |
| Consecutive rebuild equality | passed |
| Default unchanged behavior | `existing_index_reused` |
| Refresh unchanged behavior | `refresh_no_changes` |

`--rebuild` is a full deterministic rebuild. `--refresh` compares fingerprints and only performs a full deterministic refresh when sources changed. `--no-cache` is explicitly ephemeral and unavailable to later processes. Freeze output files consumed by the FreezeIndexer participate in source fingerprints.

Focused index semantics result: `8 passed`.
