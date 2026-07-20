# Adjudication Protocol

1. Freeze the annotation guideline and case order before annotation.
2. Collect two independent, blinded annotations per calibration and held-out case.
3. Compute agreement before adjudication and retain both source labels.
4. Send disagreements to an independent adjudicator without Agent or Judge outputs.
5. Record the final label, rationale, guideline version, and timestamp in an append-only log.
6. Freeze the adjudicated split hash. Any later correction creates a new dataset version.

No held-out disagreement may be removed, converted to N/A, or rewritten to match a system output.
