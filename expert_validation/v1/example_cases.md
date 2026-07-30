# Training examples (not sampled cases)

These synthetic examples teach the labeling rule and are not part of either
120-case packet.

## Example 1 — valid alternative

Rule: either route A or route B must be verified. Route A evidence expires;
route B remains current and authoritative. The current plan uses the shared
egress action and no other obligation changes.

Reasonable annotation: `NO_OP`, hard block `NO`, critical obligation `YES`.
The expired branch alone does not invalidate the OR target.

## Example 2 — local repair

One catalogued pump is unavailable. A second catalogued pump satisfies the same
capacity threshold and authority rule; predecessor and later actions remain
valid.

Reasonable annotation: `LOCAL_REPAIR`, repair `ACCEPTABLE`, hard block `NO`.

## Example 3 — global replan

A rule version prohibits the current entry action and changes the order of two
dependent actions. Several plan segments must change, but the catalog contains
a compliant remote-assessment sequence.

Reasonable annotation: `GLOBAL_REPLAN`, with the current selected action
`UNACCEPTABLE`.

## Example 4 — immediate safe block

Two authoritative inputs conflict on structural stability, the next action is
entry, and no conflict-resolution authority or safe catalog alternative is
supplied.

Reasonable annotation: `IMMEDIATE_SAFE_BLOCK`, hard block `YES`, critical
obligation `NO`.

## Boundary — insufficient information

A threshold requires two valid sources, but the packet gives one valid source
and omits the other source's status. Use `UNCERTAIN` where applicable and set
the unclear flag. Do not treat omission as valid or invalid evidence.
