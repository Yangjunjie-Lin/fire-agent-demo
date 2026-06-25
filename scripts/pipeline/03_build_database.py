from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.data_pipeline import ChunkRecord, DocumentRecord, PageRecord, read_jsonl
from fire_agent_demo.database import connect_database, database_counts, initialize_database, replace_corpus


def main() -> None:
    parser = argparse.ArgumentParser(description="Build the SQLite evidence and Fire KG database.")
    parser.add_argument("--database", type=Path, default=REPO_ROOT / "data" / "processed" / "fire_agent.db")
    parser.add_argument("--extracted", type=Path, default=REPO_ROOT / "data" / "interim" / "extracted_text")
    parser.add_argument("--chunks", type=Path, default=REPO_ROOT / "data" / "interim" / "cleaned_chunks")
    args = parser.parse_args()

    documents = read_jsonl(args.extracted / "documents.jsonl", DocumentRecord)
    pages = read_jsonl(args.extracted / "pages.jsonl", PageRecord)
    chunks = read_jsonl(args.chunks / "chunks.jsonl", ChunkRecord)
    connection = connect_database(args.database)
    initialize_database(connection)
    replace_corpus(connection, documents, pages, chunks)
    print(json.dumps(database_counts(connection), ensure_ascii=False, indent=2))
    connection.close()


if __name__ == "__main__":
    main()
