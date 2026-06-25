from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.data_pipeline import (
    DocumentRecord,
    PageRecord,
    build_quality_report,
    chunk_pages,
    read_jsonl,
    write_jsonl,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Clean extracted pages and build evidence chunks.")
    parser.add_argument("--input", type=Path, default=REPO_ROOT / "data" / "interim" / "extracted_text")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "data" / "interim" / "cleaned_chunks")
    parser.add_argument("--max-chars", type=int, default=1200)
    parser.add_argument("--overlap-chars", type=int, default=150)
    args = parser.parse_args()

    documents = read_jsonl(args.input / "documents.jsonl", DocumentRecord)
    pages = read_jsonl(args.input / "pages.jsonl", PageRecord)
    chunks = chunk_pages(pages, max_chars=args.max_chars, overlap_chars=args.overlap_chars)
    write_jsonl(args.output / "chunks.jsonl", chunks)
    report = build_quality_report(documents, chunks)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
