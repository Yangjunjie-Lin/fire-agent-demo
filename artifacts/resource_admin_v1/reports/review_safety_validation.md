# Review Safety Validation

Validated source HEAD: `eb79b82a3225ddf88ae817526ea8c421db1b8fc7`

- Config permission and explicit `--apply` are both required.
- The Service checks disabled apply before reading the Queue, and the CLI/interactive console use that Service.
- Dry-run remains available while writes are disabled.
- Only exact resolved `.jsonl` paths in `sources.review_queue_paths` are accepted.
- Outside-repository, unconfigured in-repository, wrong-extension, directory, and symbolic-link paths are rejected.
- Authorized writes use backup + temp file + `fsync` + `os.replace` + read-back/SHA validation.
- Failed validation restores the verified backup atomically, verifies the original SHA, writes a rolled-back audit record, and raises.
- Processed 4A/4B assets, formal Bundle configs, KG, and experiments are not changed.

Focused result: `8 passed`.

Validated configuration: `allow_review_queue_write=false`.
