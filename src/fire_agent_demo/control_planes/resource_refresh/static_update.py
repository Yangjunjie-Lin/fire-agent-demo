from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from fire_agent_demo.control_planes.resource_refresh.data_pipeline import (
    extract_corpus,
    normalize_text,
    sha256_file,
)
from fire_agent_demo.shared.paths import REPO_ROOT


DEFAULT_WATCHLIST_PATH = REPO_ROOT / "data" / "sources" / "static_watchlist.json"
DEFAULT_RAW_ROOT = REPO_ROOT / "data" / "raw"

DEFAULT_STATIC_UPDATE_DIR = REPO_ROOT / "data" / "interim" / "static_update"
DEFAULT_STATE_PATH = DEFAULT_STATIC_UPDATE_DIR / "source_state.json"
DEFAULT_UPDATE_CANDIDATES_PATH = (
    DEFAULT_STATIC_UPDATE_DIR / "update_candidates.jsonl"
)

PROTECTED_PROCESSED_ASSET_PATHS = [
    "data/processed/4A_cag_rules",
    "data/processed/4B_fire_kg_graphrag",
    "data/processed/4C_dynamic_tools",
]

WATCHLIST_REQUIRED_FIELDS = {
    "source_id",
    "title",
    "category",
    "source_url",
    "spider_name",
    "target_folder",
    "sample_frequency",
    "priority",
    "requires_human_review",
}

HTTP_METADATA_FIELDS = (
    "http_status",
    "content_type",
    "etag",
    "last_modified",
    "raw_body_sha256",
)

SKIP_DISCOVERED_TITLES = {
    "skip to content",
    "skip directly to search",
    "skip directly to site content",
    "here's how you know",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def as_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value

    if is_dataclass(value):
        return asdict(value)

    return {}


def repo_relative(path: Path) -> str:
    try:
        return path.resolve().relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return path.as_posix()


def resolve_repo_path(path_value: str | Path | None) -> Path | None:
    if not path_value:
        return None

    path = Path(path_value)

    if path.is_absolute():
        return path

    return REPO_ROOT / path


def canonical_url(url_value: str | None) -> str:
    if not url_value:
        return ""
    try:
        from urllib.parse import urlparse

        parsed = urlparse(str(url_value))
        return parsed._replace(fragment="").geturl()
    except Exception:
        return str(url_value)


def read_json_any(path: Path | str) -> Any:
    path = Path(path)

    if not path.exists():
        return {}

    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path | str, payload: dict[str, Any]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def read_jsonl(path: Path | str) -> list[dict[str, Any]]:
    path = Path(path)

    if not path.exists():
        return []

    records: list[dict[str, Any]] = []

    with path.open("r", encoding="utf-8", errors="replace") as stream:
        for line in stream:
            line = line.strip()

            if not line:
                continue

            records.append(json.loads(line))

    return records


def write_jsonl(path: Path | str, records: Iterable[dict[str, Any]]) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    with path.open("w", encoding="utf-8") as stream:
        for record in records:
            stream.write(
                json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n"
            )


def load_static_watchlist(
    path: Path | str = DEFAULT_WATCHLIST_PATH,
) -> list[dict[str, Any]]:
    payload = read_json_any(path)

    if isinstance(payload, dict):
        records = payload.get("sources", [])
    elif isinstance(payload, list):
        records = payload
    else:
        records = []

    output: list[dict[str, Any]] = []

    for item in records:
        if not isinstance(item, dict):
            continue

        missing = sorted(WATCHLIST_REQUIRED_FIELDS - set(item))

        if missing:
            raise ValueError(
                f"Watchlist source {item.get('source_id')!r} "
                f"missing fields: {missing}"
            )

        output.append(dict(item))

    return output


def load_source_state(
    path: Path | str = DEFAULT_STATE_PATH,
) -> dict[str, Any]:
    payload = read_json_any(path)

    if not isinstance(payload, dict):
        payload = {}

    if "sources" not in payload:
        payload["sources"] = {}

    return payload


def load_raw_metadata_records(raw_root: Path | str = DEFAULT_RAW_ROOT) -> list[dict[str, Any]]:
    """Load crawler metadata from data/raw/*.jsonl.

    This intentionally keeps compatibility with the existing data_pipeline
    convention that crawler metadata is stored as JSONL directly under data/raw.
    """
    raw_root = Path(raw_root)

    if not raw_root.exists():
        return []

    records: list[dict[str, Any]] = []

    for path in sorted(raw_root.glob("*.jsonl")):
        records.extend(read_jsonl(path))

    return records


def metadata_by_source_id(
    records: list[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    output: dict[str, dict[str, Any]] = {}

    for record in records:
        source_id = record.get("source_id")

        if source_id:
            output[str(source_id)] = record

    return output


def discovered_watchlist_items_from_metadata(
    watchlist: list[dict[str, Any]],
    metadata_records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Turn crawler-discovered child documents into reviewable sources.

    Static watchlist entries are the control surface for periodic crawling, but
    case-listing and document-index spiders often discover the actual reports
    only at crawl time. Those discovered documents still need human review, so
    the update sampler treats downloaded metadata records as synthetic,
    one-off watchlist items.
    """

    known_source_ids = {
        str(item.get("source_id"))
        for item in watchlist
        if item.get("source_id")
    }
    watchlist_by_source_id = {
        str(item.get("source_id")): item
        for item in watchlist
        if item.get("source_id")
    }
    discovered: list[dict[str, Any]] = []

    for record in metadata_records:
        source_id = str(record.get("source_id") or "")
        if not source_id or source_id in known_source_ids:
            continue

        title = str(record.get("title") or source_id)
        if title.strip().lower() in SKIP_DISCOVERED_TITLES:
            continue

        parent_source_id = str(record.get("parent_source_id") or "")
        parent = watchlist_by_source_id.get(parent_source_id)
        if parent and canonical_url(record.get("source_url")) == canonical_url(
            parent.get("source_url")
        ):
            continue

        raw_path = resolve_repo_path(record.get("raw_path"))
        if raw_path is None or not raw_path.exists():
            continue

        category = str(record.get("category") or "unknown")
        if category not in {"regulation", "case", "sop", "unknown"}:
            category = "unknown"

        discovered.append(
            {
                "source_id": source_id,
                "title": title,
                "category": category,
                "source_url": record.get("source_url")
                or record.get("source_page_url"),
                "spider_name": record.get("spider_name") or "metadata_discovered",
                "target_folder": repo_relative(raw_path.parent),
                "sample_frequency": "ad_hoc",
                "priority": record.get("priority") or "medium",
                "requires_human_review": True,
                "discovered_from_metadata": True,
                "parent_source_id": record.get("parent_source_id"),
                "source_group": record.get("source_group"),
            }
        )
        known_source_ids.add(source_id)

    return sorted(discovered, key=lambda item: str(item.get("source_id")))


def expand_watchlist_with_discovered_metadata(
    watchlist: list[dict[str, Any]],
    metadata_records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], int]:
    discovered_items = discovered_watchlist_items_from_metadata(
        watchlist,
        metadata_records,
    )
    return [*watchlist, *discovered_items], len(discovered_items)


def select_http_metadata(record: dict[str, Any]) -> dict[str, Any]:
    return {
        field: record.get(field)
        for field in HTTP_METADATA_FIELDS
    }


def build_extracted_source_index(
    raw_root: Path | str = DEFAULT_RAW_ROOT,
    source_ids: set[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Build source samples by reusing the existing offline extraction pipeline.

    This function deliberately calls foundation.data_pipeline.extract_corpus
    instead of reimplementing HTML/PDF extraction, OCR sidecar handling, text
    cleaning, page normalization, or document hash calculation.
    """
    raw_root = Path(raw_root)

    documents, pages = extract_corpus(raw_root, source_ids=source_ids)

    pages_by_source: dict[str, list[dict[str, Any]]] = {}

    for page in pages:
        page_record = as_dict(page)
        source_id = str(page_record.get("source_id") or "")

        if source_id:
            pages_by_source.setdefault(source_id, []).append(page_record)

    output: dict[str, dict[str, Any]] = {}

    for document in documents:
        doc = as_dict(document)
        source_id = str(doc.get("source_id") or "")

        if not source_id:
            continue

        source_pages = sorted(
            pages_by_source.get(source_id, []),
            key=lambda item: int(item.get("page_number") or 0),
        )

        clean_text = "\n\f\n".join(
            str(page.get("text") or "")
            for page in source_pages
        )

        raw_path = resolve_repo_path(doc.get("raw_path"))

        output[source_id] = {
            "source_id": source_id,
            "title": doc.get("title"),
            "category": doc.get("category"),
            "source_url": doc.get("source_url"),
            "raw_path": repo_relative(raw_path) if raw_path else doc.get("raw_path"),
            "file_type": doc.get("file_type"),
            "raw_hash": doc.get("content_sha256"),
            "clean_text_hash": sha256_text(clean_text) if clean_text else None,
            "clean_text_char_count": len(clean_text),
            "extraction_status": doc.get("extraction_status"),
            "language": doc.get("language"),
            "issues": doc.get("issues", []),
        }

    return output


def find_raw_file_from_watch_item(
    watch_item: dict[str, Any],
) -> Path | None:
    source_id = str(watch_item.get("source_id") or "")
    target_folder = resolve_repo_path(watch_item.get("target_folder"))

    if not source_id or not target_folder or not target_folder.exists():
        return None

    candidates = sorted(
        path
        for path in target_folder.rglob("*")
        if path.is_file()
        and path.suffix.lower() in {".pdf", ".html", ".htm"}
    )

    matching = [
        path
        for path in candidates
        if path.stem == source_id or path.stem.startswith(f"{source_id}_")
    ]

    if matching:
        return matching[-1]

    if len(candidates) == 1:
        return candidates[0]

    return None


def fallback_clean_text_hash(
    raw_path: Path,
    metadata: dict[str, Any],
) -> tuple[str | None, int]:
    """Fallback used only when extract_corpus did not produce a source sample.

    It does not replace the formal data pipeline. It only gives the update
    orchestrator a conservative hash for already downloaded HTML/TXT artifacts.
    PDFs intentionally return no clean hash here because PDF extraction belongs
    to foundation.data_pipeline.extract_corpus.
    """
    text_path = resolve_repo_path(metadata.get("text_path"))

    if text_path and text_path.exists():
        text = normalize_text(
            text_path.read_text(encoding="utf-8", errors="replace")
        )
        return sha256_text(text), len(text)

    if raw_path.suffix.lower() in {".html", ".htm", ".txt"}:
        text = normalize_text(
            raw_path.read_text(encoding="utf-8", errors="replace")
        )
        return sha256_text(text), len(text)

    return None, 0


def build_current_source_samples(
    watchlist: list[dict[str, Any]],
    *,
    raw_root: Path | str = DEFAULT_RAW_ROOT,
    extracted_index: dict[str, dict[str, Any]] | None = None,
    metadata_records: list[dict[str, Any]] | None = None,
    sampled_at: str | None = None,
) -> list[dict[str, Any]]:
    sampled_at = sampled_at or utc_now_iso()
    raw_root = Path(raw_root)

    if extracted_index is None:
        extracted_index = build_extracted_source_index(
            raw_root,
            source_ids={
                str(item["source_id"])
                for item in watchlist
                if item.get("source_id")
            },
        )

    if metadata_records is None:
        metadata_records = load_raw_metadata_records(raw_root)

    metadata_index = metadata_by_source_id(metadata_records)

    samples: list[dict[str, Any]] = []

    for watch_item in watchlist:
        source_id = str(watch_item["source_id"])

        base = {
            "source_id": source_id,
            "title": watch_item.get("title"),
            "category": watch_item.get("category"),
            "source_url": watch_item.get("source_url"),
            "spider_name": watch_item.get("spider_name"),
            "target_folder": watch_item.get("target_folder"),
            "sample_frequency": watch_item.get("sample_frequency"),
            "priority": watch_item.get("priority"),
            "requires_human_review": bool(
                watch_item.get("requires_human_review", True)
            ),
            "parent_source_id": watch_item.get("parent_source_id"),
            "source_group": watch_item.get("source_group"),
            "discovered_from_metadata": bool(
                watch_item.get("discovered_from_metadata", False)
            ),
            "sampled_at": sampled_at,
        }

        metadata = metadata_index.get(source_id, {})
        http_metadata = select_http_metadata(metadata)
        extracted = extracted_index.get(source_id)

        if extracted:
            samples.append(
                {
                    **base,
                    **extracted,
                    **http_metadata,
                    "sample_status": "sampled",
                }
            )
            continue

        raw_path = (
            resolve_repo_path(metadata.get("raw_path"))
            or find_raw_file_from_watch_item(watch_item)
        )

        if raw_path is None or not raw_path.exists():
            samples.append(
                {
                    **base,
                    "sample_status": "error",
                    "error_type": "raw_file_not_found",
                    "raw_hash": None,
                    "clean_text_hash": None,
                    "clean_text_char_count": 0,
                }
            )
            continue

        raw_hash = sha256_file(raw_path)
        clean_text_hash, clean_text_char_count = fallback_clean_text_hash(
            raw_path,
            metadata,
        )

        samples.append(
            {
                **base,
                "sample_status": "sampled",
                "raw_path": repo_relative(raw_path),
                "file_type": raw_path.suffix.lower().lstrip("."),
                "raw_hash": raw_hash,
                "clean_text_hash": clean_text_hash,
                "clean_text_char_count": clean_text_char_count,
                "extraction_status": "fallback_metadata_sample",
                **http_metadata,
            }
        )

    return samples


def detect_source_changes(
    watchlist: list[dict[str, Any]],
    current_samples: list[dict[str, Any]],
    previous_state: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    previous_sources = as_dict((previous_state or {}).get("sources"))
    current_by_source = {
        str(item.get("source_id")): item
        for item in current_samples
        if item.get("source_id")
    }

    changes: list[dict[str, Any]] = []

    for watch_item in watchlist:
        source_id = str(watch_item["source_id"])

        sample = current_by_source.get(
            source_id,
            {
                "source_id": source_id,
                "sample_status": "error",
                "error_type": "source_not_sampled",
            },
        )

        previous = as_dict(previous_sources.get(source_id))

        if sample.get("sample_status") == "error":
            change_status = "error"
        elif not previous:
            change_status = "new"
        elif (
            sample.get("raw_hash") == previous.get("raw_hash")
            and sample.get("clean_text_hash") == previous.get("clean_text_hash")
        ):
            change_status = "unchanged"
        else:
            change_status = "changed"

        changes.append(
            {
                **sample,
                "change_status": change_status,
                "previous_raw_hash": previous.get("raw_hash"),
                "previous_clean_text_hash": previous.get("clean_text_hash"),
                "current_raw_hash": sample.get("raw_hash"),
                "current_clean_text_hash": sample.get("clean_text_hash"),
                "previous_etag": previous.get("etag"),
                "previous_last_modified": previous.get("last_modified"),
                "current_etag": sample.get("etag"),
                "current_last_modified": sample.get("last_modified"),
            }
        )

    return changes


def build_update_candidate(change: dict[str, Any]) -> dict[str, Any]:
    source_id = str(change.get("source_id") or "")

    digest_input = "|".join(
        [
            source_id,
            str(change.get("current_raw_hash") or ""),
            str(change.get("current_clean_text_hash") or ""),
        ]
    )

    candidate_id = (
        "UPD_"
        + hashlib.sha1(digest_input.encode("utf-8")).hexdigest()[:16].upper()
    )

    return {
        "candidate_id": candidate_id,
        "source_id": source_id,
        "title": change.get("title"),
        "category": change.get("category"),
        "source_url": change.get("source_url"),
        "spider_name": change.get("spider_name"),
        "target_folder": change.get("target_folder"),
        "raw_path": change.get("raw_path"),
        "change_status": change.get("change_status"),
        "previous_raw_hash": change.get("previous_raw_hash"),
        "current_raw_hash": change.get("current_raw_hash"),
        "previous_clean_text_hash": change.get("previous_clean_text_hash"),
        "current_clean_text_hash": change.get("current_clean_text_hash"),
        "http_status": change.get("http_status"),
        "content_type": change.get("content_type"),
        "etag": change.get("etag"),
        "last_modified": change.get("last_modified"),
        "raw_body_sha256": change.get("raw_body_sha256"),
        "parent_source_id": change.get("parent_source_id"),
        "source_group": change.get("source_group"),
        "discovered_from_metadata": bool(change.get("discovered_from_metadata")),
        "previous_etag": change.get("previous_etag"),
        "previous_last_modified": change.get("previous_last_modified"),
        "current_etag": change.get("current_etag"),
        "current_last_modified": change.get("current_last_modified"),
        "clean_text_char_count": change.get("clean_text_char_count", 0),
        "sampled_at": change.get("sampled_at"),
        "requires_human_review": True,
        "review_status": "pending",
        "approved_for_ingestion": False,
        "auto_ingestion_allowed": False,
        "ingestion_target": "manual_review_only",
        "notes": [
            "Candidate generated by Static Knowledge Refresh Orchestrator v1.",
            "No Normative Rule / Knowledge-Evidence / Operational State processed assets are updated by this step.",
            "Final ingestion requires human review and a separate future ingestion step.",
        ],
    }


def build_update_candidates(
    changes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        build_update_candidate(change)
        for change in changes
        if change.get("change_status") in {"new", "changed"}
    ]


def merge_update_candidates(
    existing_candidates: list[dict[str, Any]],
    new_candidates: list[dict[str, Any]],
    *,
    merged_at: str | None = None,
) -> list[dict[str, Any]]:
    merged_at = merged_at or utc_now_iso()

    existing_by_id = {
        str(candidate.get("candidate_id")): dict(candidate)
        for candidate in existing_candidates
        if candidate.get("candidate_id")
    }

    new_ids = {
        str(candidate.get("candidate_id"))
        for candidate in new_candidates
        if candidate.get("candidate_id")
    }

    for candidate in new_candidates:
        candidate_id = str(candidate.get("candidate_id") or "")

        if not candidate_id:
            continue

        if candidate_id in existing_by_id:
            existing = existing_by_id[candidate_id]
            preserved_review_fields = {
                "review_status": existing.get("review_status"),
                "approved_for_ingestion": existing.get(
                    "approved_for_ingestion",
                    False,
                ),
            }

            existing_by_id[candidate_id] = {
                **existing,
                **candidate,
                **preserved_review_fields,
                "latest_seen_at": merged_at,
                "stale_in_latest_run": False,
            }
        else:
            existing_by_id[candidate_id] = {
                **candidate,
                "first_seen_at": candidate.get("sampled_at") or merged_at,
                "latest_seen_at": merged_at,
                "stale_in_latest_run": False,
            }

    for candidate_id, candidate in existing_by_id.items():
        if candidate_id not in new_ids:
            candidate["stale_in_latest_run"] = True
            candidate["last_missing_at"] = merged_at

    return sorted(
        existing_by_id.values(),
        key=lambda item: str(item.get("candidate_id")),
    )


def build_source_state(
    samples: list[dict[str, Any]],
    *,
    previous_state: dict[str, Any] | None = None,
    updated_at: str | None = None,
) -> dict[str, Any]:
    previous_sources = as_dict((previous_state or {}).get("sources"))
    sources: dict[str, dict[str, Any]] = {}

    for sample in samples:
        source_id = str(sample.get("source_id") or "")

        if not source_id:
            continue

        if sample.get("sample_status") == "error":
            previous = as_dict(previous_sources.get(source_id))

            if previous:
                preserved = dict(previous)
                preserved["last_sample_error"] = {
                    "sampled_at": sample.get("sampled_at"),
                    "error_type": sample.get("error_type"),
                    "sample_status": sample.get("sample_status"),
                }
                sources[source_id] = preserved

            continue

        sources[source_id] = {
            "source_id": sample.get("source_id"),
            "title": sample.get("title"),
            "category": sample.get("category"),
            "source_url": sample.get("source_url"),
            "raw_path": sample.get("raw_path"),
            "raw_hash": sample.get("raw_hash"),
            "clean_text_hash": sample.get("clean_text_hash"),
            "clean_text_char_count": sample.get(
                "clean_text_char_count",
                0,
            ),
            "sampled_at": sample.get("sampled_at"),
            "sample_status": sample.get("sample_status"),
            "http_status": sample.get("http_status"),
            "content_type": sample.get("content_type"),
            "etag": sample.get("etag"),
            "last_modified": sample.get("last_modified"),
            "raw_body_sha256": sample.get("raw_body_sha256"),
            "parent_source_id": sample.get("parent_source_id"),
            "source_group": sample.get("source_group"),
            "discovered_from_metadata": sample.get("discovered_from_metadata"),
        }

    return {
        "stage": "static_source_state_v1",
        "updated_at": updated_at or utc_now_iso(),
        "sources": sources,
    }


def summarize_static_update(
    *,
    watchlist: list[dict[str, Any]],
    changes: list[dict[str, Any]],
    candidates: list[dict[str, Any]],
    base_watchlist_source_count: int | None = None,
    discovered_source_count: int = 0,
    candidates_path: Path | str = DEFAULT_UPDATE_CANDIDATES_PATH,
    state_path: Path | str = DEFAULT_STATE_PATH,
) -> dict[str, Any]:
    base_watchlist_source_count = (
        len(watchlist)
        if base_watchlist_source_count is None
        else base_watchlist_source_count
    )
    return {
        "stage": "static_knowledge_refresh_v1",
        "mode": "offline_static_update_orchestration",
        "watchlist_source_count": len(watchlist),
        "base_watchlist_source_count": base_watchlist_source_count,
        "discovered_metadata_source_count": discovered_source_count,
        "sampled_source_count": sum(
            change.get("change_status") != "error"
            for change in changes
        ),
        "new_source_count": sum(
            change.get("change_status") == "new"
            for change in changes
        ),
        "changed_source_count": sum(
            change.get("change_status") == "changed"
            for change in changes
        ),
        "unchanged_source_count": sum(
            change.get("change_status") == "unchanged"
            for change in changes
        ),
        "error_source_count": sum(
            change.get("change_status") == "error"
            for change in changes
        ),
        "candidate_count": len(candidates),
        "auto_ingestion_allowed": False,
        "processed_asset_update_allowed": False,
        "processed_asset_paths_touched": [],
        "protected_processed_asset_paths": PROTECTED_PROCESSED_ASSET_PATHS,
        "candidate_path": str(candidates_path),
        "state_path": str(state_path),
        "next_stage": "human_review_queue",
    }


def run_static_update_sampling(
    *,
    watchlist_path: Path | str = DEFAULT_WATCHLIST_PATH,
    raw_root: Path | str = DEFAULT_RAW_ROOT,
    state_path: Path | str = DEFAULT_STATE_PATH,
    candidates_path: Path | str = DEFAULT_UPDATE_CANDIDATES_PATH,
    categories: Iterable[str] | None = None,
    spiders: Iterable[str] | None = None,
    previous_state: dict[str, Any] | None = None,
    current_samples: list[dict[str, Any]] | None = None,
    persist: bool = True,
) -> dict[str, Any]:
    base_watchlist = load_static_watchlist(watchlist_path)
    metadata_records = load_raw_metadata_records(raw_root)
    watchlist, discovered_source_count = expand_watchlist_with_discovered_metadata(
        base_watchlist,
        metadata_records,
    )
    category_set = {
        str(item)
        for item in categories or []
        if str(item).strip()
    }
    spider_set = {
        str(item)
        for item in spiders or []
        if str(item).strip()
    }
    if category_set or spider_set:
        watchlist = [
            item
            for item in watchlist
            if (
                not category_set
                or str(item.get("category")) in category_set
            )
            and (
                not spider_set
                or str(item.get("spider_name")) in spider_set
            )
        ]
        discovered_source_count = sum(
            bool(item.get("discovered_from_metadata"))
            for item in watchlist
        )

    if previous_state is None:
        previous_state = load_source_state(state_path)

    if current_samples is None:
        current_samples = build_current_source_samples(
            watchlist,
            raw_root=raw_root,
            metadata_records=metadata_records,
        )

    changes = detect_source_changes(
        watchlist,
        current_samples,
        previous_state,
    )
    candidates = build_update_candidates(changes)
    merged_candidates = candidates

    if persist:
        write_json(
            state_path,
            build_source_state(
                current_samples,
                previous_state=previous_state,
            ),
        )
        existing_candidates = read_jsonl(candidates_path)
        merged_candidates = merge_update_candidates(
            existing_candidates,
            candidates,
        )
        write_jsonl(candidates_path, merged_candidates)

    summary = summarize_static_update(
        watchlist=watchlist,
        changes=changes,
        candidates=candidates,
        base_watchlist_source_count=len(base_watchlist),
        discovered_source_count=discovered_source_count,
        candidates_path=candidates_path,
        state_path=state_path,
    )

    return {
        **summary,
        "source_statuses": [
            {
                "source_id": change.get("source_id"),
                "change_status": change.get("change_status"),
                "sample_status": change.get("sample_status"),
                "error_type": change.get("error_type"),
            }
            for change in changes
        ],
        "merged_candidate_count": len(merged_candidates),
    }
