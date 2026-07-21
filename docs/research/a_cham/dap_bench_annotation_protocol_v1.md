# Annotation Protocol v1

Expert-Curated cases use a blind protocol: two independent annotators and one adjudicator. Annotators receive scenario/state/event/material evidence only and never see A-CHAM, baseline predictions, method identity, or hidden labels. Annotator identity is stored as a one-way hash.

The annotation form records validity, critical dependencies, hard blockers, logical groups, event effect, affected actions/steps, certificate revocation, correct mode, acceptable repair constraints, and release verdict. `curated/annotations.py` implements schema validation, double-annotation bundles, conservative adjudication, Cohen kappa, nominal Krippendorff alpha, raw agreement, critical-label agreement, mode agreement, and hard-block agreement.

The repository currently has 120 curated templates but no completed human double annotation. They remain `UNKNOWN_GOLD` for hard component/method metrics and are reported as pending rather than fabricated expert agreement. Completing annotation requires a new frozen annotation artifact and checksum update.
