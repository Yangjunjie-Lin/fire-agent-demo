from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.data_pipeline import DocumentRecord, PageRecord, export_clean_documents, read_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description="Export complete cleaned UTF-8 text documents.")
    parser.add_argument("--input", type=Path, default=REPO_ROOT / "data" / "interim" / "extracted_text")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "data" / "interim" / "cleaned_documents")
    args = parser.parse_args()
    documents = read_jsonl(args.input / "documents.jsonl", DocumentRecord)
    pages = read_jsonl(args.input / "pages.jsonl", PageRecord)
    manifest = export_clean_documents(documents, pages, args.output)
    print(json.dumps({"exported_documents": len(manifest), "output": str(args.output)}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
