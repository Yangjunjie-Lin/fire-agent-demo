# A-CHAM CCCS v1 correctness-small

This package exercises the bounded Batch 1 semantic slice. It contains a fire
emergency residual-planning instance and an industrial robot lockout/recovery
instance with distinct actions, resources and evidence identities.

Gold is constructed only by `ExhaustiveGlobalOracle`. Method views contain the
source program, concrete input certificate and declared transition rules, but
never the oracle state/transition hashes. `A-CHAM-CCCS-Reference` compiles the
arena and feature quotient; `A-CHAM-CCCS-Oracle` directly interprets source and
concrete-certificate semantics.

Passing this benchmark means bounded exhaustive agreement only. It is not a
formal proof, a release theorem, or a paper-ready artifact pipeline.

