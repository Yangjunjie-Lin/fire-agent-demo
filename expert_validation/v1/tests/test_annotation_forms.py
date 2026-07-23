from __future__ import annotations

import json
from pathlib import Path
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def workbook_xml(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        return "\n".join(
            archive.read(name).decode("utf-8", errors="ignore")
            for name in archive.namelist()
            if name.endswith(".xml")
        )


def test_forms_are_valid_blind_workbooks_with_all_aliases() -> None:
    for suffix in ("a", "b"):
        packet = [
            json.loads(line)
            for line in (ROOT / f"blind_packet_annotator_{suffix}.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()
        ]
        path = ROOT / f"annotation_form_annotator_{suffix}.xlsx"
        assert zipfile.is_zipfile(path)
        text = workbook_xml(path)
        assert "Instructions" in text
        assert "Annotation Form" in text
        assert "Label Reference" in text
        assert all(row["annotator_case_id"] in text for row in packet)
        assert "A-CHAM" not in text
        assert "benchmark Gold" not in text
