# Source Configuration

This directory stores data-source configuration, not crawler outputs.

Current file:

```text
static_watchlist.json   source watchlist used by static refresh workflows
```

`static_watchlist.json` describes sources that the controlled static refresh
pipeline may inspect. It should be treated like configuration for source
selection and monitoring.

Downloaded files, extracted source text, metadata records, and download logs do
not belong here:

```text
data/raw/       original downloaded/source evidence and crawler metadata
data/interim/   rebuildable extraction, cleaning, and review staging outputs
data/runtime/   local run logs and audit traces
```

Keep this directory small and declarative so future source changes are easy to
review.

