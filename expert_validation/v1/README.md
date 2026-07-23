# Expert validation package v1

This directory freezes a 120-case, two-annotator, blind expert-validity study
for DAP-Bench. The annotators receive only their own JSONL packet and matching
Excel form. They must not receive `internal/blind_alias_map.json`,
`frozen_case_manifest.json`, `sampling_report.json`, model outputs, or any
benchmark reference labels.

The package contains the same underlying 120 cases in both packets, with
different order and aliases. The frozen balance is 3 domains × 4 decision
modes × 10 cases. The modes used for sampling are never exposed in the packet.

Current status:

```text
real_human_annotations = 0
annotation_execution_status = PENDING_HUMAN
agreement_status = PENDING
```

The files in `completed_annotations/` are empty templates. They are not expert
labels. Real-world execution and external actuation are prohibited throughout
the study.

## Operator checklist

1. Verify the package with `python expert_validation/v1/scripts/validate_annotation_packet.py`.
2. Give packet/form A to annotator A and packet/form B to annotator B.
3. Keep annotators independent until both completed files are frozen.
4. Validate each completed JSONL file with
   `validate_completed_annotations.py`.
5. Compute initial agreement with `compute_inter_annotator_agreement.py`.
6. Adjudicate disagreements only, then export a separate expert Gold.

No paid API, remote embedding, model judge, or model prediction is needed.
