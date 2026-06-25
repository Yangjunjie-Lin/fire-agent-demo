from __future__ import annotations

import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from fire_agent_demo.data_pipeline import build_quality_report, chunk_pages, export_clean_documents, extract_corpus, write_jsonl
from fire_agent_demo.database import connect_database, database_counts, initialize_database, replace_corpus
from fire_agent_demo.kg_builder import build_candidate_kg


def main() -> None:
    raw = REPO_ROOT / "data" / "raw"
    extracted = REPO_ROOT / "data" / "interim" / "extracted_text"
    cleaned = REPO_ROOT / "data" / "interim" / "cleaned_chunks"
    cleaned_documents = REPO_ROOT / "data" / "interim" / "cleaned_documents"
    database_path = REPO_ROOT / "data" / "processed" / "fire_agent.db"

    documents, pages = extract_corpus(raw)
    chunks = chunk_pages(pages)
    write_jsonl(extracted / "documents.jsonl", documents)
    write_jsonl(extracted / "pages.jsonl", pages)
    write_jsonl(cleaned / "chunks.jsonl", chunks)
    report = build_quality_report(documents, chunks)
    report["cleaned_document_exports"] = len(
        export_clean_documents(documents, pages, cleaned_documents)
    )
    cleaned.mkdir(parents=True, exist_ok=True)
    (cleaned / "quality_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    connection = connect_database(database_path)
    initialize_database(connection)
    replace_corpus(connection, documents, pages, chunks)
    report["candidate_kg"] = build_candidate_kg(connection)
    report["database"] = database_counts(connection)
    connection.close()
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
