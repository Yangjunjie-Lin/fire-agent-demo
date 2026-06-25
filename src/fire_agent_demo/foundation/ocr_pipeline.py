"""Local OCR utilities for scanned PDF sources.

OCR results are stored as page-level JSONL sidecars.  The raw PDF remains
immutable and its SHA-256 is recorded so stale OCR can never be applied to a
changed source file.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .data_pipeline import _infer_source_id, sha256_file


def find_pdftoppm() -> Path:
    executable = shutil.which("pdftoppm")
    if executable:
        return Path(executable)
    bundled = (
        Path.home()
        / ".cache"
        / "codex-runtimes"
        / "codex-primary-runtime"
        / "dependencies"
        / "native"
        / "poppler"
        / "Library"
        / "bin"
        / "pdftoppm.exe"
    )
    if bundled.exists():
        return bundled
    raise RuntimeError("pdftoppm was not found; install Poppler or set it on PATH")


def _weighted_confidence(lines: list[list[Any]]) -> float:
    total_weight = sum(max(1, len(str(line[1]))) for line in lines)
    if not total_weight:
        return 0.0
    return sum(float(line[2]) * max(1, len(str(line[1]))) for line in lines) / total_weight


def ocr_pdf(
    pdf_path: Path,
    output_path: Path,
    raw_root: Path,
    dpi: int = 200,
) -> list[dict[str, Any]]:
    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        raise RuntimeError(
            "Local Chinese OCR requires rapidocr-onnxruntime: "
            "pip install rapidocr-onnxruntime"
        ) from exc

    source_id = _infer_source_id(pdf_path)
    source_hash = sha256_file(pdf_path)
    pdftoppm = find_pdftoppm()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temp_parent = raw_root.parent.parent / "tmp" / "pdfs"
    temp_parent.mkdir(parents=True, exist_ok=True)
    engine = RapidOCR()
    records: list[dict[str, Any]] = []

    with tempfile.TemporaryDirectory(prefix=f"ocr_{source_id}_", dir=temp_parent) as directory:
        prefix = Path(directory) / "page"
        subprocess.run(
            [str(pdftoppm), "-png", "-r", str(dpi), str(pdf_path), str(prefix)],
            check=True,
            capture_output=True,
        )
        image_paths = sorted(Path(directory).glob("page-*.png"))
        if not image_paths:
            raise RuntimeError(f"Poppler rendered no pages for {pdf_path}")

        for page_number, image_path in enumerate(image_paths, start=1):
            result, _elapsed = engine(str(image_path))
            lines = result or []
            text = "\n".join(str(line[1]).strip() for line in lines if str(line[1]).strip())
            scores = [float(line[2]) for line in lines]
            records.append(
                {
                    "source_id": source_id,
                    "raw_path": pdf_path.relative_to(raw_root.parent.parent).as_posix(),
                    "source_sha256": source_hash,
                    "page_number": page_number,
                    "text": text,
                    "line_count": len(lines),
                    "mean_confidence": round(_weighted_confidence(lines), 6),
                    "minimum_confidence": round(min(scores), 6) if scores else 0.0,
                    "engine": "rapidocr_onnxruntime",
                    "dpi": dpi,
                }
            )

    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return records


def ocr_pdf_pages(
    pdf_path: Path,
    page_numbers: list[int],
    output_path: Path,
    raw_root: Path,
    dpi: int = 200,
) -> list[dict[str, Any]]:
    """OCR selected 1-based pages and merge them into a source sidecar."""

    try:
        from rapidocr_onnxruntime import RapidOCR
    except ImportError as exc:
        raise RuntimeError(
            "Local OCR requires rapidocr-onnxruntime: pip install rapidocr-onnxruntime"
        ) from exc

    source_id = _infer_source_id(pdf_path)
    source_hash = sha256_file(pdf_path)
    pdftoppm = find_pdftoppm()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[int, dict[str, Any]] = {}
    if output_path.exists():
        for line in output_path.read_text(encoding="utf-8").splitlines():
            record = json.loads(line)
            if record.get("source_sha256") == source_hash:
                existing[int(record["page_number"])] = record

    temp_parent = raw_root.parent.parent / "tmp" / "pdfs"
    temp_parent.mkdir(parents=True, exist_ok=True)
    engine = RapidOCR()
    with tempfile.TemporaryDirectory(prefix=f"ocr_pages_{source_id}_", dir=temp_parent) as directory:
        for page_number in sorted(set(page_numbers)):
            image_path = Path(directory) / f"page-{page_number}.png"
            prefix = image_path.with_suffix("")
            subprocess.run(
                [
                    str(pdftoppm), "-f", str(page_number), "-l", str(page_number),
                    "-singlefile", "-png", "-r", str(dpi), str(pdf_path), str(prefix),
                ],
                check=True,
                capture_output=True,
            )
            result, _elapsed = engine(str(image_path))
            lines = result or []
            text = "\n".join(str(line[1]).strip() for line in lines if str(line[1]).strip())
            scores = [float(line[2]) for line in lines]
            existing[page_number] = {
                "source_id": source_id,
                "raw_path": pdf_path.relative_to(raw_root.parent.parent).as_posix(),
                "source_sha256": source_hash,
                "page_number": page_number,
                "text": text,
                "line_count": len(lines),
                "mean_confidence": round(_weighted_confidence(lines), 6),
                "minimum_confidence": round(min(scores), 6) if scores else 0.0,
                "engine": "rapidocr_onnxruntime",
                "dpi": dpi,
            }

    records = [existing[number] for number in sorted(existing)]
    with output_path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    return [existing[number] for number in sorted(set(page_numbers))]


def find_scanned_pdfs(raw_root: Path, minimum_sample_chars: int = 100) -> list[Path]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Scanned-PDF discovery requires pypdf: pip install pypdf") from exc

    scanned: list[Path] = []
    for path in sorted(raw_root.rglob("*.pdf")):
        reader = PdfReader(str(path))
        indices = sorted({0, max(0, len(reader.pages) // 2), max(0, len(reader.pages) - 1)})
        sample_chars = sum(len((reader.pages[index].extract_text() or "").strip()) for index in indices)
        if sample_chars < minimum_sample_chars:
            scanned.append(path)
    return scanned


def find_empty_pdf_pages(raw_root: Path) -> list[tuple[Path, list[int]]]:
    """Find individual pages without an extractable text layer."""

    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("Empty-page discovery requires pypdf: pip install pypdf") from exc
    output: list[tuple[Path, list[int]]] = []
    for path in sorted(raw_root.rglob("*.pdf")):
        reader = PdfReader(str(path))
        empty = [
            index + 1
            for index, page in enumerate(reader.pages)
            if not (page.extract_text() or "").strip()
        ]
        if empty and len(empty) < len(reader.pages):
            output.append((path, empty))
    return output


def sidecar_is_current(path: Path, source_sha256: str) -> bool:
    if not path.exists():
        return False
    try:
        with path.open("r", encoding="utf-8") as stream:
            first_line = stream.readline()
        return json.loads(first_line).get("source_sha256") == source_sha256
    except (OSError, json.JSONDecodeError):
        return False


def sidecar_has_current_pages(path: Path, source_sha256: str, page_numbers: list[int]) -> bool:
    if not path.exists():
        return False
    try:
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    except (OSError, json.JSONDecodeError):
        return False
    current_pages = {
        int(record["page_number"])
        for record in records
        if record.get("source_sha256") == source_sha256
    }
    return set(page_numbers).issubset(current_pages)
