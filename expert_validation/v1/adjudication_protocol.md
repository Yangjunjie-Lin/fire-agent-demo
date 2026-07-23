# Adjudication protocol

1. Both annotators finish completely independent blind annotation.
2. They do not discuss cases before both files are validated and checksum
   frozen.
3. The coordinator computes and archives initial agreement before adjudication.
4. Only cases with at least one categorical disagreement enter adjudication.
5. The adjudicator sees case facts and the two human labels, never model,
   baseline, expected, score, or benchmark-reference outputs.
6. The two original annotation files remain immutable and are never overwritten.
7. Adjudicated labels are written to a separate JSONL output.
8. The expert Gold is exported separately after every disagreement is resolved.
9. Every changed field has a reason code: `GUIDELINE_CLARIFICATION`,
   `EVIDENCE_INTERPRETATION`, `AUTHORITY_SCOPE`, `INFORMATION_INSUFFICIENT`,
   `ANNOTATION_ERROR`, or `OTHER_DOCUMENTED`.
10. Source annotations, adjudication log, adjudicated output, and manifest
    receive immutable SHA-256 checksums.

The scripts create templates but do not invent adjudications. The Phase A
template outputs contain zero records and status `PENDING_HUMAN`.
