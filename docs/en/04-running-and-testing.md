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

Effective mode precedence is explicit request override, then runtime
`default_mode`, then `deterministic`. `llm_api` uses the generic
`openai_compatible` adapter; provider identity is configured independently
with `LLM_PROVIDER_ID`. API, timeout, parsing, or validation failure uses the
complete deterministic fallback. See
[`generic_llm_interface_v1.md`](generic_llm_interface_v1.md).
