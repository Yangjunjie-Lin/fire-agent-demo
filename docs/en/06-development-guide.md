# Development Guide

## Setup

Use Python 3.12 or a close version.

```powershell
python -m pip install -r requirements.txt
```

OCR page image conversion depends on Poppler `pdftoppm` when OCR scripts are used.

## Recommended Verification

```powershell
python -m compileall src scripts tests
python -m unittest tests/test_admin_control_panel_v2.py -v
python scripts/admin/01_admin_control_panel_v2.py --version-details
```

Smoke test:

```powershell
python scripts/admin/01_admin_control_panel_v2.py `
  --non-interactive `
  --full-system-walkthrough `
  --operator Junjie `
  --admin-password demo-admin `
  --scenario "购物中心三楼电气间起火，浓烟较大，疑似有人被困。" `
  --review pending `
  --no-runtime-write
```

Broader suite:

```powershell
python -m unittest discover -s tests -v
```

## Script Layout

```text
scripts/admin/                      # current admin facade and full-system walkthrough route
scripts/showcase_prototype.py        # older prototype showcase / registry route
scripts/showcase_secure_pipeline.py  # secure showcase
scripts/demo/                        # module-level demos
scripts/pipeline/                    # data processing / static refresh
root-level *_demo_*.py               # compatibility wrappers only
```

Legacy root script wrappers are kept for compatibility and should not be used as new documentation examples.

## Branches

Recommended branch names:

- `feature/*`
- `docs/*`
- `fix/*`
- `refactor/*`

Recommended next branch:

```text
feature/capability-invocation-matrix-v1
```

## Do Not Commit Secrets

Do not commit:

- `.demo_keys/`
- `*.pem`
- `*.key`
- `.env`
- generated audit logs
- runtime database artifacts

## Generated Data

Usually do not commit:

- `data/raw/`
- `data/interim/`
- `data/indexes/`
- generated runtime records

Do not modify `data/processed/` as part of documentation work.

