# Full-system Scripts

These scripts provide Layer 3 safe full-system invocation.

The main presentation route remains:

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

The local wrapper is:

```powershell
python scripts/full_system/01_full_system_walkthrough.py --no-runtime-write
```

