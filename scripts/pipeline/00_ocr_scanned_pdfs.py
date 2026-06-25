from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.data_pipeline import OCR_REVIEW_THRESHOLD, _infer_source_id, sha256_file
from fire_agent_demo.ocr_pipeline import (
    find_empty_pdf_pages,
    find_scanned_pdfs,
    ocr_pdf,
    ocr_pdf_pages,
    sidecar_has_current_pages,
    sidecar_is_current,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="OCR scanned PDFs into page-level JSONL sidecars.")
    parser.add_argument("--raw", type=Path, default=REPO_ROOT / "data" / "raw")
    parser.add_argument("--pdf", type=Path, action="append", help="Specific PDF; may be supplied more than once")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "data" / "interim" / "ocr_text")
    parser.add_argument("--dpi", type=int, default=200)
    parser.add_argument("--force", action="store_true", help="Re-run OCR even when the PDF hash matches the sidecar")
    parser.add_argument(
        "--skip-partial-pages", action="store_true",
        help="Do not OCR isolated pages that have no PDF text layer",
    )
    args = parser.parse_args()

    pdfs = args.pdf or find_scanned_pdfs(args.raw)
    summaries = []
    for pdf_path in pdfs:
        pdf_path = pdf_path.resolve()
        source_id = _infer_source_id(pdf_path)
        output_path = args.output / f"{source_id}.jsonl"
        source_hash = sha256_file(pdf_path)
        if not args.force and sidecar_is_current(output_path, source_hash):
            records = [json.loads(line) for line in output_path.read_text(encoding="utf-8").splitlines()]
            status = "cached"
        else:
            records = ocr_pdf(pdf_path, output_path, args.raw.resolve(), args.dpi)
            status = "generated"
        summaries.append(
            {
                "source_id": source_id,
                "status": status,
                "pages": len(records),
                "characters": sum(len(record["text"]) for record in records),
                "mean_confidence": round(
                    sum(record["mean_confidence"] for record in records) / len(records), 6
                ),
                "review_pages": [
                    record["page_number"]
                    for record in records
                    if record["mean_confidence"] < OCR_REVIEW_THRESHOLD
                ],
            }
        )
    if not args.pdf and not args.skip_partial_pages:
        for pdf_path, page_numbers in find_empty_pdf_pages(args.raw):
            pdf_path = pdf_path.resolve()
            source_id = _infer_source_id(pdf_path)
            output_path = args.output / f"{source_id}.jsonl"
            source_hash = sha256_file(pdf_path)
            if not args.force and sidecar_has_current_pages(output_path, source_hash, page_numbers):
                status = "cached"
                records = [
                    json.loads(line)
                    for line in output_path.read_text(encoding="utf-8").splitlines()
                    if json.loads(line).get("page_number") in page_numbers
                ]
            else:
                status = "generated"
                records = ocr_pdf_pages(
                    pdf_path, page_numbers, output_path, args.raw.resolve(), args.dpi
                )
            summaries.append(
                {
                    "source_id": source_id,
                    "status": status,
                    "partial_pages": page_numbers,
                    "text_pages": [record["page_number"] for record in records if record["text"]],
                    "blank_pages": [record["page_number"] for record in records if not record["text"]],
                }
            )
    print(json.dumps(summaries, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
