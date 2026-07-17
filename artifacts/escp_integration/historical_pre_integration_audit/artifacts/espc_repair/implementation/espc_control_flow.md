# ESCP control flow

Before: Agent Brain actions → ESCP audit attachment → Safety Checker reads original actions.

After: Agent Brain upstream actions → bounded catalog-only plans → semantic supports → deterministic scoring/disqualification → stable selector → verifier → one-shot bounded revision when allowed → authoritative merge → Safety Checker reads verified ESCP actions. Any error clears candidate actions and requires HITL.
