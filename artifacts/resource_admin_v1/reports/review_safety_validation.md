# Review Safety Validation

Validated source HEAD: `6a964f729c65d8e025ae9ecd15d967820b6428d8`

- Config permission and explicit `--apply` are both required.
- Dry-run remains available while writes are disabled.
- Only exact resolved `.jsonl` paths in `sources.review_queue_paths` are accepted.
- Outside-repository, unconfigured, wrong-extension, directory, and symbolic-link paths are rejected.
- Authorized writes use backup, temp file, `fsync`, atomic replace, and read-back/SHA validation.
- Failed validation restores and verifies the original bytes before raising.
- Processed 4A/4B assets, formal Bundle configs, KG, and experiments are not changed.

Resource Admin tests: `60 passed`.

Validated configuration: `allow_review_queue_write=false`.
