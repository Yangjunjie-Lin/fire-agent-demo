# Contributing

This is currently a research prototype.

## Setup

```powershell
python -m pip install -r requirements.txt
```

## Tests

```powershell
python -m unittest discover -s tests -v
```

## Branches

- `feature/*`
- `docs/*`
- `fix/*`
- `refactor/*`

## Commit Messages

Prefer concise action-led messages:

- `Add ...`
- `Fix ...`
- `Update ...`
- `Refactor ...`
- `Document ...`

## Do Not Commit Secrets

Do not commit `.demo_keys/`, private keys, generated audit logs, `.env` files, or real operational data.
