# Running and Testing

```bash
python scripts/run_scenario.py \
  --scenario "Shopping mall electrical-room fire with heavy smoke." \
  --agent-brain-mode llm_mock \
  --output-language en \
  --full

python -m compileall src scripts tests
python -m pytest tests -q
```

Effective mode precedence is explicit request override, then runtime `default_mode`, then `deterministic`. The only currently supported API provider is `siliconflow`; API, timeout, parsing, or validation failure uses deterministic fallback.
