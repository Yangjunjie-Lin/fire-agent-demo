# Interim Data

This directory is a rebuildable cache for offline processing. It is useful for
debugging and speeding up local runs, but it is not the final knowledge asset
layer.

Typical flow:

```text
data/raw/
  -> extracted_text/ or ocr_text/
  -> cleaned_documents/
  -> cleaned_chunks/
  -> entity_candidates/ and relation_candidates/
  -> data/processed/
```

Current subdirectories may include:

```text
extracted_text/        text extracted from raw PDF, HTML, or TXT inputs
ocr_text/              OCR sidecars for scanned or low-text PDFs
cleaned_documents/     normalized document-level text
cleaned_chunks/        chunked text and quality reports
entity_candidates/     candidate entity extraction outputs
relation_candidates/   candidate relation extraction outputs
case_summaries/        intermediate case-level summaries
static_update/         static refresh state, candidates, and review queue
```

Guideline: `data/interim/` can be removed and rebuilt; `data/raw/` and
`data/processed/` should not be removed casually.

Only this README is intended to be tracked by git. Generated files under this
directory should remain ignored unless a future fixture is intentionally promoted
as sample data.

