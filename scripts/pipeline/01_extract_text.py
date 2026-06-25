from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.data_pipeline import extract_corpus, write_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description="Extract traceable text from raw PDF/HTML files.")
    parser.add_argument("--raw", type=Path, default=REPO_ROOT / "data" / "raw")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "data" / "interim" / "extracted_text")
    args = parser.parse_args()

    documents, pages = extract_corpus(args.raw)
    write_jsonl(args.output / "documents.jsonl", documents)
    write_jsonl(args.output / "pages.jsonl", pages)
    summary = {
        "documents": len(documents),
        "pages": len(pages),
        "ready": sum(item.extraction_status == "ready" for item in documents),
        "needs_ocr": sum(item.extraction_status == "needs_ocr" for item in documents),
        "needs_attachment": sum(item.extraction_status == "needs_attachment" for item in documents),
        "metadata_only": sum(item.extraction_status == "metadata_only" for item in documents),
        "duplicates": sum(item.extraction_status == "duplicate" for item in documents),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
