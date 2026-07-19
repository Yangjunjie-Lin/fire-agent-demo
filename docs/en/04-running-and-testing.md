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
[`01-system-architecture.md`](01-system-architecture.md).

## Live model capability evaluation

Live calls are opt-in and must use newly rotated credentials supplied through
the shell environment. Never put a credential in a command, YAML file, fixture,
log, or artifact. Start with offline help/dry-run commands:

```bash
python scripts/evaluation/live_models/run_live_model_evaluation.py --help
python scripts/evaluation/live_models/run_live_model_evaluation.py probe-agent \
  --provider-config configs/providers/ainsv_openai_compatible.example.yaml \
  --models gpt-5.6-sol --variants medium --dry-run
python scripts/evaluation/live_models/run_live_model_evaluation.py probe-judge --dry-run
```

Only after explicit paid-run confirmation should a probe use `LLM_API_KEY` or
`DEEPEVAL_JUDGE_API_KEY`. The Agent probe freezes a capability profile;
prediction generation consumes that profile. DeepEval reads frozen predictions
only and remains outside the runtime authority chain. Use `aggregate` followed
by `plot` to reproduce tables and figures from frozen CSVs.
