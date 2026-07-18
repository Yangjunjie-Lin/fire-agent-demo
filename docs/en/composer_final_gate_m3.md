# Composer + Final Gate M3

M3 is a deterministic, safety-bounded presentation and release layer. It
projects canonical Safety Checker M2 and HITL authority into language-independent
content units, applies a closed visibility policy, constructs a deterministic
render plan, verifies exact structured/text equivalence, and selectively
releases a user-safe response.

The authority chain remains:

`Agent Brain → ESCP → Safety Checker → HITL → Deterministic Composer → Final Gate`

Composer has presentation-only authority. It cannot call an LLM, create or
approve an action, modify risk, restore blocked/revision actions, or authorize
execution. Final Gate controls output visibility and release only; it can reduce
but never expand upstream authority.

Canonical M3 artifacts are `ContentUnit`, `StructuredBriefingV2`, `RenderPlan`,
`FinalGateDecisionV3`, `UserVisibleResponse`, and
`FinalReleaseAssuranceCertificate`. Legacy `approved_candidate_actions`,
`display_text`, `final_response`, and `final_response_allowed` remain
compatibility views, not authority.

Blocked action notices are generic policy statements. They never expose the
blocked operational instruction. Conditional actions require a Safety-bound
HITL release receipt. Chinese and English rendering share the same content-unit,
action, citation, omission, and release-status sets.

The certificate is a deterministic audit-integrity certificate. It is not a
cryptographic signature, formal proof, production certification, or evidence of
real-world readiness. The development benchmark uses deterministic policy
fixtures and synthetic adversarial cases; it is not firefighter-expert Gold or
a human-usability study. Real-world automatic execution is always disabled.
