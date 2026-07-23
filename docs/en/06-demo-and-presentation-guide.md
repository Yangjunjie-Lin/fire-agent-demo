# Demo and Presentation Guide

```bash
python scripts/run_scenario.py \
  --scenario "Shopping mall electrical-room fire with heavy smoke and possible trapped occupants." \
  --agent-brain-mode llm_mock \
  --output-language en \
  --full
```

Present the constrained action catalog, validated model selection, deterministic Safety/HITL checks, and blocked user-visible response separately from audit-only internals. Do not describe the prototype as a command or field-execution system.

The Prototype Admin Control Panel accepts the same research-only image observation without adding a second pipeline:

```bash
python scripts/admin/01_admin_control_panel_v2.py \
  --non-interactive --no-runtime-write \
  --operator demo --admin-password "<demo-password>" \
  --scenario "Warehouse fire report." \
  --image examples/vision/local/fire_sample.jpg \
  --vision-config configs/runtime/stages/vision_provider_v1.yaml
```

The panel labels this as `research-only`, `image observation`, and `no real-world alerting`. It delegates to the canonical supervisor; it does not implement image inference, risk logic, persistence, or notification itself.
