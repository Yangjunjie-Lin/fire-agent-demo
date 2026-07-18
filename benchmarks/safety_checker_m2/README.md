# Safety Checker M2 benchmark

This is an offline deterministic development fixture set. Each case declares
`annotation_source`; no row is represented as firefighter-expert gold. The
`deterministic_policy_fixture` rows exercise the explicit M2 contract, while
`synthetic_adversarial_case` rows are generated attack mutations. A future
expert annotation and adjudication study must replace or extend these fixtures
before any paper-facing claim.

The current set contains 47 cases, including deterministic Risk × Confidence
boundary fixtures and synthetic confirmation-bypass mutations. The v1
comparison is a `controlled_v1_offline_approximation`, not an exact replay of
historical v1 runtime behavior.

The benchmark never calls an LLM, DeepEval judge, external API, or real-world
execution system. The evaluation time is fixed to make freshness decisions
reproducible.
