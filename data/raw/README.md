# Raw Data

This directory is the original evidence and crawler output layer. It is useful
for provenance and rebuilds, but online demo reasoning should not read from it
directly.

Current source groups:

```text
cases/                  fire or workplace incident case materials
regulations/            regulation and code source documents
sop/                    SOP, emergency response, and training materials
structured_incidents/   structured incident source records
```

Top-level JSONL files may include:

```text
*_metadata.jsonl        crawler/source metadata records
*_download_log.jsonl    download or crawl logs
```

The metadata files are part of provenance tracking. The download logs are useful
for debugging crawler runs and reconstructing data acquisition history. Their
presence at the raw layer is intentional, not a processed asset boundary.

## Usage

Offline foundation scripts may read from `data/raw/` and write rebuildable
outputs to `data/interim/`.

Reviewed outputs may later be promoted into `data/processed/` through controlled
refresh or promote steps.

Do not delete raw source material casually. Do not move raw metadata into
`data/processed/`, and do not treat download logs as evaluation results or
runtime audit records.

Only this README and deliberate small sample fixtures should be tracked by git.
Raw downloaded documents, metadata, and logs should generally remain local or be
stored in a separate data artifact channel.
