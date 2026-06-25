from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

REPO_ROOT = Path(__file__).resolve().parents[2]


def main() -> None:
    parser = argparse.ArgumentParser(description="Validate the complete cleaned corpus.")
    parser.add_argument("--database", type=Path, default=REPO_ROOT / "data" / "processed" / "fire_agent.db")
    parser.add_argument("--manifest", type=Path, default=REPO_ROOT / "data" / "interim" / "cleaned_documents" / "manifest.json")
    parser.add_argument("--output", type=Path, default=REPO_ROOT / "data" / "interim" / "cleaned_documents" / "audit_report.json")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    connection = sqlite3.connect(args.database)
    connection.row_factory = sqlite3.Row
    missing_files: list[str] = []
    hash_mismatches: list[str] = []
    replacement_character_docs: list[str] = []
    mojibake_docs: list[str] = []
    for item in manifest:
        path = REPO_ROOT / item["output_path"]
        if not path.exists():
            missing_files.append(item["source_id"])
            continue
        content = path.read_text(encoding="utf-8")
        if hashlib.sha256(content.encode("utf-8")).hexdigest() != item["text_sha256"]:
            hash_mismatches.append(item["source_id"])
        if "\ufffd" in content:
            replacement_character_docs.append(item["source_id"])
        if any(marker in content for marker in ("Ã", "Â", "â€", "ä¸")):
            mojibake_docs.append(item["source_id"])

    ready_sources = {
        row[0]
        for row in connection.execute("SELECT source_id FROM sources WHERE extraction_status='ready'")
    }
    exported_sources = {item["source_id"] for item in manifest}
    review_pages = [
        dict(row)
        for row in connection.execute(
            "SELECT source_id, page_number, ocr_confidence FROM pages WHERE quality_status='review'"
        )
    ]
    blank_pages = [
        dict(row)
        for row in connection.execute(
            "SELECT source_id, page_number FROM pages WHERE quality_status='empty'"
        )
    ]
    report = {
        "integrity_check": connection.execute("PRAGMA integrity_check").fetchone()[0],
        "foreign_key_errors": len(connection.execute("PRAGMA foreign_key_check").fetchall()),
        "exported_documents": len(manifest),
        "total_exported_characters": sum(item["char_count"] for item in manifest),
        "database_chunks": connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0],
        "page_quality": {
            row["quality_status"]: row["count"]
            for row in connection.execute(
                "SELECT quality_status, COUNT(*) count FROM pages GROUP BY quality_status"
            )
        },
        "review_pages": review_pages,
        "blank_pages": blank_pages,
        "ready_sources_not_exported": sorted(ready_sources - exported_sources),
        "missing_files": missing_files,
        "hash_mismatches": hash_mismatches,
        "replacement_character_docs": replacement_character_docs,
        "mojibake_docs": mojibake_docs,
        "needs_ocr": connection.execute(
            "SELECT COUNT(*) FROM sources WHERE extraction_status='needs_ocr'"
        ).fetchone()[0],
        "needs_attachment": connection.execute(
            "SELECT COUNT(*) FROM sources WHERE extraction_status='needs_attachment'"
        ).fetchone()[0],
    }
    critical = any(
        (
            report["integrity_check"] != "ok",
            report["foreign_key_errors"],
            report["ready_sources_not_exported"],
            missing_files,
            hash_mismatches,
            replacement_character_docs,
            mojibake_docs,
            report["needs_ocr"],
            report["needs_attachment"],
        )
    )
    report["status"] = "failed" if critical else ("pass_with_review" if review_pages else "passed")
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))
    connection.close()
    if critical:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
