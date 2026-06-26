# Development Guide

## Setup

Use Python 3.12 or a close version.

```powershell
python -m pip install -r requirements.txt
```

OCR page image conversion depends on Poppler `pdftoppm` when OCR scripts are used.

## Tests

```powershell
python -m unittest discover -s tests -v
```

## Script Layout

```text
scripts/
├── pipeline/
├── demo/
├── _compat.py
└── *.py
```

Prefer grouped paths for new work:

```powershell
python scripts/demo/10_demo_behavior.py
python scripts/pipeline/run_data_pipeline.py
```

Legacy root script wrappers are kept for compatibility.

## Source Layout

```text
src/fire_agent_demo/
├── input/
├── agent/
├── knowledge/
├── tools/
├── security/
├── foundation/
└── *.py
```

New business code should use the layered modules rather than adding implementation to root compatibility wrappers.

## Branches

Recommended branch names:

- `feature/*`
- `docs/*`
- `fix/*`
- `refactor/*`

## Commit Messages

Recommended prefixes:

- `Add ...`
- `Fix ...`
- `Update ...`
- `Refactor ...`
- `Document ...`

## Do Not Commit Secrets

Do not commit:

- `.demo_keys/`
- `*.pem`
- `*.key`
- `.env`
- `data/processed/audit/*.jsonl`

## Generated Data

Usually do not commit:

- `data/raw/`
- `data/interim/`
- `data/indexes/`
- `data/processed/fire_agent.db`

The curated processed JSON/JSONL assets under 4A, 4B, and 4C are the current demo contract.
