"""Traceable extraction and cleaning for the fire-agent document corpus.

Raw files are immutable.  This module writes line-oriented intermediate records so
every retrieval chunk retains its source file, page number and content hash.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable, Iterator


MOJIBAKE_MARKERS = ("Ã", "Â", "â€", "â€œ", "â€", "ä¸", "å", "æ", "ç", "é")
OCR_REVIEW_THRESHOLD = 0.90
CP1252_REVERSE = {
    "€": 0x80,
    "‚": 0x82,
    "ƒ": 0x83,
    "„": 0x84,
    "…": 0x85,
    "†": 0x86,
    "‡": 0x87,
    "ˆ": 0x88,
    "‰": 0x89,
    "Š": 0x8A,
    "‹": 0x8B,
    "Œ": 0x8C,
    "Ž": 0x8E,
    "‘": 0x91,
    "’": 0x92,
    "“": 0x93,
    "”": 0x94,
    "•": 0x95,
    "–": 0x96,
    "—": 0x97,
    "˜": 0x98,
    "™": 0x99,
    "š": 0x9A,
    "›": 0x9B,
    "œ": 0x9C,
    "ž": 0x9E,
    "Ÿ": 0x9F,
}


@dataclass
class DocumentRecord:
    source_id: str
    title: str
    category: str
    source_url: str | None
    access_date: str | None
    file_type: str
    raw_path: str
    content_sha256: str
    byte_size: int
    page_count: int
    extraction_method: str
    extraction_status: str
    language: str
    text_char_count: int
    duplicate_of: str | None = None
    source_group: str | None = None
    issues: list[str] = field(default_factory=list)


@dataclass
class PageRecord:
    source_id: str
    page_number: int
    text: str
    char_count: int
    extraction_method: str
    quality_status: str
    ocr_confidence: float | None = None


@dataclass
class ChunkRecord:
    chunk_id: str
    source_id: str
    page_start: int
    page_end: int
    text: str
    content_sha256: str
    char_count: int
    token_estimate: int
    language: str
    quality_status: str


class _FallbackHTMLTextExtractor(HTMLParser):
    """Dependency-free fallback used when BeautifulSoup is unavailable."""

    BLOCKS = {"p", "div", "article", "main", "section", "li", "br", "h1", "h2", "h3", "h4", "tr"}
    SKIP = {"script", "style", "nav", "footer", "header", "form", "aside", "noscript", "svg"}

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self._skip_depth += 1
        if tag in self.BLOCKS and not self._skip_depth:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self._skip_depth:
            self._skip_depth -= 1
        elif tag in self.BLOCKS and not self._skip_depth:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        if not self._skip_depth:
            self._parts.append(data)

    @property
    def text(self) -> str:
        return "".join(self._parts)


def _mojibake_score(text: str) -> int:
    return sum(text.count(marker) for marker in MOJIBAKE_MARKERS)


def _decode_mojibake_segment(text: str) -> str:
    raw = bytearray()
    try:
        for char in text:
            code = ord(char)
            if code <= 0xFF:
                raw.append(code)
            elif char in CP1252_REVERSE:
                raw.append(CP1252_REVERSE[char])
            else:
                return text
        candidate = bytes(raw).decode("utf-8")
    except (UnicodeDecodeError, ValueError):
        return text
    return candidate if _mojibake_score(candidate) < _mojibake_score(text) else text


def repair_mojibake(text: str) -> str:
    """Undo the common UTF-8-as-cp1252/latin-1 corruption in crawler output."""

    return "\n".join(_decode_mojibake_segment(line) for line in text.splitlines())


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def detect_language(text: str) -> str:
    sample = text[:10000]
    cjk = len(re.findall(r"[\u3400-\u9fff]", sample))
    latin = len(re.findall(r"[A-Za-z]", sample))
    if cjk and latin and 0.15 <= cjk / (cjk + latin) <= 0.85:
        return "mixed"
    if cjk > latin * 0.25:
        return "zh"
    if latin:
        return "en"
    return "unknown"


def normalize_text(text: str) -> str:
    text = repair_mojibake(text)
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00a0", " ").replace("\u200b", "")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def clean_document_title(title: str) -> str:
    title = repair_mojibake(title)
    title = re.sub(r"\s+", " ", title).strip()
    title = re.sub(r"\s*\.PDF,?\s*\d+(?:\.\d+)?\s*MB\s*$", "", title, flags=re.I)
    title = re.sub(r"(?<=[\u4e00-\u9fff”’)])20\d{2}-\d{2}-\d{2}$", "", title)
    return title.strip()


def normalize_ocr_text(text: str) -> str:
    """Apply a small, auditable fire-domain correction layer to OCR text.

    The OCR sidecar stays untouched. Corrections happen only in the cleaned
    evidence layer and should remain conservative enough to be reviewed.
    """

    text = normalize_text(text)
    text = text.replace("蔬散", "疏散").replace("出人口", "出入口")
    text = re.sub(r"(?<=[A-Z0-9./])一(?=20\d{2})", "—", text)
    return text


PAGE_NUMBER_RE = re.compile(r"^(?:[-—]\s*)?\d{1,4}(?:\s*[-—])?$")
ROMAN_ARTIFACT_RE = re.compile(r"^[IVXLC]{1,4}$")
STANDARD_RUNNING_HEADER_RE = re.compile(
    r"^[A-Z]{1,6}(?:/T)?\s*\d+(?:\.\d+)?\s*[—-]\s*\d{4}$", re.I
)
STRUCTURED_LINE_RE = re.compile(
    r"^(?:"
    r"第[一二三四五六七八九十百0-9]+[编章节条款部分]|"
    r"\d+(?:\.\d+)+(?:\s|[^0-9])|"
    r"[a-zA-Z][)）]|"
    r"[（(][一二三四五六七八九十百0-9a-zA-Z]+[)）]"
    r")"
)


def reflow_page_text(text: str) -> str:
    """Remove page artifacts and rejoin wrapped Chinese prose conservatively."""

    language = detect_language(text)
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    cleaned: list[str] = []
    for index, line in enumerate(lines):
        if PAGE_NUMBER_RE.fullmatch(line):
            continue
        if ROMAN_ARTIFACT_RE.fullmatch(line) and len(line) <= 3:
            continue
        if index <= 1 and STANDARD_RUNNING_HEADER_RE.fullmatch(line):
            continue
        cleaned.append(line)

    if language not in {"zh", "mixed"}:
        return normalize_text("\n".join(cleaned))

    paragraphs: list[str] = []
    for line in cleaned:
        if not paragraphs:
            paragraphs.append(line)
            continue
        previous = paragraphs[-1]
        starts_structure = bool(STRUCTURED_LINE_RE.match(line))
        previous_is_marker = bool(re.fullmatch(r"[a-zA-Z][)）]", previous))
        previous_complete = bool(re.search(r"[。！？!?；;：:]$", previous))
        if previous_is_marker:
            paragraphs[-1] = previous + line
        elif starts_structure or previous_complete:
            paragraphs.append(line)
        else:
            separator = " " if re.search(r"[A-Za-z0-9]$", previous) and re.match(r"[A-Za-z0-9]", line) else ""
            paragraphs[-1] = previous + separator + line
    return normalize_text("\n".join(paragraphs))


def _extract_html(raw: bytes) -> str:
    try:
        from bs4 import BeautifulSoup  # type: ignore

        soup = BeautifulSoup(raw, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "form", "aside", "noscript", "svg"]):
            tag.decompose()

        candidates = list(soup.find_all(["article", "main"]))
        candidates.extend(
            soup.find_all(
                attrs={
                    "class": re.compile(r"(?:article|content|detail|trs_editor|正文)", re.I)
                }
            )
        )
        candidates.extend(
            soup.find_all(
                attrs={"id": re.compile(r"(?:article|content|detail|main|正文)", re.I)}
            )
        )

        def score(node: Any) -> float:
            text = node.get_text("\n", strip=True)
            link_text = " ".join(link.get_text(" ", strip=True) for link in node.find_all("a"))
            return len(text) - 1.5 * len(link_text)

        viable = [node for node in candidates if len(node.get_text(" ", strip=True)) >= 300]
        root = max(viable, key=score) if viable else (soup.body or soup)
        return root.get_text("\n", strip=True)
    except ImportError:
        parser = _FallbackHTMLTextExtractor()
        parser.feed(raw.decode("utf-8", errors="replace"))
        return parser.text


def _remove_repeated_page_lines(page_texts: list[str]) -> list[str]:
    if len(page_texts) < 3:
        return page_texts
    occurrences: Counter[str] = Counter()
    for text in page_texts:
        normalized = {line.strip() for line in text.splitlines() if 2 <= len(line.strip()) <= 100}
        occurrences.update(normalized)
    threshold = max(3, int(len(page_texts) * 0.35))
    repeated = {line for line, count in occurrences.items() if count >= threshold}
    output: list[str] = []
    for text in page_texts:
        lines = [line for line in text.splitlines() if line.strip() not in repeated]
        output.append(normalize_text("\n".join(lines)))
    return output


def _load_metadata(raw_root: Path) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for path in sorted(raw_root.glob("*.jsonl")):
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            for line in stream:
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if record.get("source_id"):
                    record["title"] = repair_mojibake(str(record.get("title", "")))
                    records.append(record)
    return records


def _metadata_for(path: Path, records: list[dict[str, Any]]) -> dict[str, Any]:
    stem = path.stem
    candidates = [
        record
        for record in records
        if stem == str(record.get("source_id"))
        or stem.startswith(str(record.get("source_id")) + "_")
    ]
    if candidates:
        return candidates[-1]
    return {}


def _infer_source_id(path: Path) -> str:
    match = re.match(r"(SRC_(?:REG|CASE)_\d+)", path.stem)
    return match.group(1) if match else path.stem


def _infer_category(path: Path) -> str:
    lowered = {part.lower() for part in path.parts}
    if "cases" in lowered:
        return "case"
    if "sop" in lowered:
        return "sop"
    if "regulations" in lowered:
        return "regulation"
    return "unknown"


def _load_ocr_sidecar(
    raw_root: Path, source_id: str, source_sha256: str, page_count: int
) -> list[dict[str, Any]] | None:
    path = raw_root.parent / "interim" / "ocr_text" / f"{source_id}.jsonl"
    if not path.exists():
        return None
    records: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            record = json.loads(line)
            if record.get("source_sha256") != source_sha256:
                return None
            records.append(record)
    records.sort(key=lambda item: int(item["page_number"]))
    return records


def iter_source_files(raw_root: Path) -> Iterator[Path]:
    """Yield canonical raw documents; crawler-generated TXT copies are excluded."""

    yield from sorted(
        path
        for path in raw_root.rglob("*")
        if path.is_file() and path.suffix.lower() in {".pdf", ".html", ".htm"}
    )


def extract_corpus(
    raw_root: Path,
    *,
    source_ids: set[str] | None = None,
) -> tuple[list[DocumentRecord], list[PageRecord]]:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise RuntimeError("PDF extraction requires pypdf: pip install pypdf") from exc

    metadata_records = _load_metadata(raw_root)
    attachment_parents = {
        str(record["parent_source_id"])
        for record in metadata_records
        if record.get("parent_source_id")
    }
    documents: list[DocumentRecord] = []
    pages: list[PageRecord] = []
    seen_hashes: dict[str, str] = {}
    seen_text_hashes: dict[str, str] = {}

    for path in iter_source_files(raw_root):
        metadata = _metadata_for(path, metadata_records)
        source_id = str(metadata.get("source_id") or _infer_source_id(path))
        if source_ids is not None and source_id not in source_ids:
            continue
        title = str(metadata.get("title") or path.stem)
        category = str(metadata.get("category") or _infer_category(path))
        file_hash = sha256_file(path)
        duplicate_of = seen_hashes.get(file_hash)
        relative_path = path.relative_to(raw_root.parent.parent).as_posix()
        issues: list[str] = []
        extracted_pages: list[str] = []
        method: str

        page_quality = "ready"
        page_confidences: list[float | None] = []
        page_methods: list[str] = []
        if path.suffix.lower() == ".pdf":
            method = "pypdf"
            reader = PdfReader(str(path))
            for page in reader.pages:
                try:
                    extracted_pages.append(normalize_text(page.extract_text() or ""))
                except Exception as exc:  # damaged individual pages should not abort the corpus
                    extracted_pages.append("")
                    issues.append(f"page_extract_error:{type(exc).__name__}")
            extracted_pages = _remove_repeated_page_lines(extracted_pages)
            page_methods = ["pypdf"] * len(extracted_pages)
            page_confidences = [None] * len(extracted_pages)
            ocr_records = _load_ocr_sidecar(raw_root, source_id, file_hash, len(extracted_pages))
            ocr_by_page = {
                int(record["page_number"]): record for record in (ocr_records or [])
            }
            if sum(map(len, extracted_pages)) < max(100, len(extracted_pages) * 20):
                if len(ocr_by_page) == len(extracted_pages):
                    extracted_pages = [
                        normalize_ocr_text(str(ocr_by_page[index]["text"]))
                        for index in range(1, len(extracted_pages) + 1)
                    ]
                    page_confidences = [
                        float(ocr_by_page[index]["mean_confidence"])
                        for index in range(1, len(extracted_pages) + 1)
                    ]
                    page_methods = [
                        str(ocr_by_page[index].get("engine") or "ocr")
                        for index in range(1, len(extracted_pages) + 1)
                    ]
                    method = page_methods[0]
                    issues.append("ocr_applied")
                    review_pages = [
                        index + 1
                        for index, confidence in enumerate(page_confidences)
                        if confidence < OCR_REVIEW_THRESHOLD
                    ]
                    if review_pages:
                        issues.append("ocr_review_pages:" + ",".join(map(str, review_pages)))
                else:
                    issues.append("needs_ocr")
            elif ocr_by_page:
                applied_pages: list[int] = []
                for page_number, text in enumerate(extracted_pages, start=1):
                    record = ocr_by_page.get(page_number)
                    if text or not record or not str(record.get("text", "")).strip():
                        continue
                    extracted_pages[page_number - 1] = normalize_ocr_text(str(record["text"]))
                    page_confidences[page_number - 1] = float(record["mean_confidence"])
                    page_methods[page_number - 1] = str(record.get("engine") or "ocr")
                    applied_pages.append(page_number)
                if applied_pages:
                    method = "pypdf+rapidocr_onnxruntime"
                    issues.append("partial_ocr_applied:" + ",".join(map(str, applied_pages)))
            extracted_pages = [reflow_page_text(text) for text in extracted_pages]
        else:
            method = "html"
            raw_html = path.read_bytes()
            extracted_pages = [normalize_text(_extract_html(raw_html))]
            if category == "case" and re.search(rb"href\s*=\s*[\"'][^\"']+\.pdf", raw_html, re.I):
                if source_id in attachment_parents:
                    issues.append("linked_pdf_attachment_downloaded")
                else:
                    issues.append("linked_pdf_attachment_not_downloaded")
                page_quality = "metadata_only"

        language = detect_language("\n".join(extracted_pages))
        text_hash = hashlib.sha256("\n\f\n".join(extracted_pages).encode("utf-8")).hexdigest()
        if not duplicate_of and sum(map(len, extracted_pages)):
            duplicate_of = seen_text_hashes.get(text_hash)
        if duplicate_of:
            status = "duplicate"
        elif "needs_ocr" in issues:
            status = "needs_ocr"
        elif "linked_pdf_attachment_not_downloaded" in issues:
            status = "needs_attachment"
        elif "linked_pdf_attachment_downloaded" in issues:
            status = "metadata_only"
        else:
            status = "ready"
        documents.append(
            DocumentRecord(
                source_id=source_id,
                title=clean_document_title(title),
                category=category,
                source_url=metadata.get("source_url"),
                access_date=metadata.get("access_date"),
                file_type=path.suffix.lower().lstrip("."),
                raw_path=relative_path,
                content_sha256=file_hash,
                byte_size=path.stat().st_size,
                page_count=len(extracted_pages),
                extraction_method=method,
                extraction_status=status,
                language=language,
                text_char_count=sum(map(len, extracted_pages)),
                duplicate_of=duplicate_of,
                source_group=metadata.get("source_group"),
                issues=sorted(set(issues)),
            )
        )
        if not duplicate_of:
            seen_hashes[file_hash] = source_id
            if sum(map(len, extracted_pages)):
                seen_text_hashes[text_hash] = source_id
            for page_number, text in enumerate(extracted_pages, start=1):
                pages.append(
                    PageRecord(
                        source_id=source_id,
                        page_number=page_number,
                        text=text,
                        char_count=len(text),
                        extraction_method=(page_methods[page_number - 1] if page_methods else method),
                        quality_status=(
                            "review"
                            if page_confidences
                            and page_confidences[page_number - 1] is not None
                            and page_confidences[page_number - 1] < OCR_REVIEW_THRESHOLD
                            else (page_quality if text else "empty")
                        ),
                        ocr_confidence=(page_confidences[page_number - 1] if page_confidences else None),
                    )
                )

    return documents, pages


def _split_oversized(text: str, limit: int) -> list[str]:
    pieces: list[str] = []
    remaining = text.strip()
    while len(remaining) > limit:
        boundary = max(
            remaining.rfind("。", 0, limit + 1),
            remaining.rfind(". ", 0, limit + 1),
            remaining.rfind("\n", 0, limit + 1),
            remaining.rfind(" ", 0, limit + 1),
        )
        if boundary < limit // 2:
            boundary = limit
        else:
            boundary += 1
        pieces.append(remaining[:boundary].strip())
        remaining = remaining[boundary:].strip()
    if remaining:
        pieces.append(remaining)
    return pieces


def chunk_pages(
    pages: Iterable[PageRecord], max_chars: int = 1200, overlap_chars: int = 150
) -> list[ChunkRecord]:
    chunks: list[ChunkRecord] = []
    by_source: dict[str, list[PageRecord]] = {}
    for page in pages:
        by_source.setdefault(page.source_id, []).append(page)

    for source_id, source_pages in by_source.items():
        for page in sorted(source_pages, key=lambda item: item.page_number):
            if not page.text or page.quality_status != "ready":
                continue
            units = re.split(r"(?<=[。！？!?；;])\s*|\n{2,}", page.text)
            units = [piece for unit in units for piece in _split_oversized(unit, max_chars) if piece]
            current = ""
            ordinal = 0
            for unit in units:
                candidate = f"{current}\n{unit}".strip() if current else unit
                if current and len(candidate) > max_chars:
                    ordinal += 1
                    chunks.append(_make_chunk(source_id, page.page_number, ordinal, current))
                    overlap = current[-overlap_chars:].lstrip() if overlap_chars else ""
                    current = f"{overlap}\n{unit}".strip()
                else:
                    current = candidate
            if current:
                ordinal += 1
                chunks.append(_make_chunk(source_id, page.page_number, ordinal, current))
    return chunks


def _make_chunk(source_id: str, page_number: int, ordinal: int, text: str) -> ChunkRecord:
    text = normalize_text(text)
    content_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    identity = f"{source_id}|{page_number}|{ordinal}|{content_hash}".encode("utf-8")
    chunk_id = "CHK_" + hashlib.sha1(identity).hexdigest()[:16].upper()
    return ChunkRecord(
        chunk_id=chunk_id,
        source_id=source_id,
        page_start=page_number,
        page_end=page_number,
        text=text,
        content_sha256=content_hash,
        char_count=len(text),
        token_estimate=max(1, len(text) // (2 if detect_language(text) == "zh" else 4)),
        language=detect_language(text),
        quality_status="ready",
    )


def write_jsonl(path: Path, records: Iterable[Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as stream:
        for record in records:
            payload = asdict(record) if hasattr(record, "__dataclass_fields__") else record
            stream.write(json.dumps(payload, ensure_ascii=False, sort_keys=True) + "\n")


def read_jsonl(path: Path, record_type: type[Any] | None = None) -> list[Any]:
    output: list[Any] = []
    with path.open("r", encoding="utf-8") as stream:
        for line in stream:
            payload = json.loads(line)
            output.append(record_type(**payload) if record_type else payload)
    return output


def build_quality_report(documents: list[DocumentRecord], chunks: list[ChunkRecord]) -> dict[str, Any]:
    return {
        "document_count": len(documents),
        "ready_count": sum(document.extraction_status == "ready" for document in documents),
        "duplicate_count": sum(document.extraction_status == "duplicate" for document in documents),
        "needs_ocr_count": sum(document.extraction_status == "needs_ocr" for document in documents),
        "needs_attachment_count": sum(document.extraction_status == "needs_attachment" for document in documents),
        "metadata_only_count": sum(document.extraction_status == "metadata_only" for document in documents),
        "ocr_applied_count": sum("ocr_applied" in document.issues for document in documents),
        "chunk_count": len(chunks),
        "total_clean_chars": sum(chunk.char_count for chunk in chunks),
        "by_category": dict(Counter(document.category for document in documents)),
        "by_language": dict(Counter(document.language for document in documents)),
        "needs_ocr": [document.raw_path for document in documents if document.extraction_status == "needs_ocr"],
        "needs_attachment": [
            document.raw_path for document in documents if document.extraction_status == "needs_attachment"
        ],
        "duplicates": [
            {"raw_path": document.raw_path, "duplicate_of": document.duplicate_of}
            for document in documents
            if document.extraction_status == "duplicate"
        ],
    }


def export_clean_documents(
    documents: Iterable[DocumentRecord],
    pages: Iterable[PageRecord],
    output_dir: Path,
) -> list[dict[str, Any]]:
    """Export one complete, page-addressable UTF-8 text file per canonical source."""

    output_dir.mkdir(parents=True, exist_ok=True)
    page_map: dict[str, list[PageRecord]] = {}
    for page in pages:
        if page.quality_status in {"ready", "review"} and page.text:
            page_map.setdefault(page.source_id, []).append(page)

    manifest: list[dict[str, Any]] = []
    for document in sorted(documents, key=lambda item: item.source_id):
        if document.extraction_status != "ready":
            continue
        source_pages = sorted(page_map.get(document.source_id, []), key=lambda item: item.page_number)
        if not source_pages:
            continue
        safe_prefix = re.sub(r"[^A-Za-z0-9_-]+", "_", document.source_id)[:80].strip("_")
        suffix = hashlib.sha1(document.source_id.encode("utf-8")).hexdigest()[:8]
        filename = f"{safe_prefix}_{suffix}.txt"
        path = output_dir / filename
        parts = [
            f"title: {document.title}",
            f"source_id: {document.source_id}",
            f"category: {document.category}",
            f"language: {document.language}",
            f"source_url: {document.source_url or ''}",
            f"extraction_method: {document.extraction_method}",
        ]
        review_pages = [page.page_number for page in source_pages if page.quality_status == "review"]
        for page in source_pages:
            review_label = " [OCR REVIEW REQUIRED]" if page.quality_status == "review" else ""
            parts.extend(("", f"===== PAGE {page.page_number}{review_label} =====", "", page.text))
        content = "\n".join(parts).strip() + "\n"
        path.write_text(content, encoding="utf-8", newline="\n")
        manifest.append(
            {
                "source_id": document.source_id,
                "title": document.title,
                "category": document.category,
                "language": document.language,
                "page_count": len(source_pages),
                "char_count": sum(page.char_count for page in source_pages),
                "extraction_method": document.extraction_method,
                "review_pages": review_pages,
                "output_path": path.relative_to(output_dir.parent.parent.parent).as_posix(),
                "text_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            }
        )
    (output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8", newline="\n"
    )
    return manifest
