import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse

import scrapy
from bs4 import BeautifulSoup


DEFAULT_INCLUDE_KEYWORDS = [
    "火灾",
    "消防",
    "防火",
    "灭火",
    "疏散",
    "逃生",
    "火警",
    "烟气",
    "爆炸",
    "燃气",
    "危险品",
    "危化品",
    "易燃",
    "公众聚集场所",
    "高层建筑",
    "仓库",
    "厂房",
    "养老院",
    "医院",
    "餐饮场所",
    "施工现场",
    "fire",
    "firefighting",
    "fire safety",
    "evacuation",
    "emergency response",
    "explosion",
    "smoke",
    "hazmat",
    "flammable",
    "combustible",
    "sprinkler",
    "fire alarm",
    "escape route",
    "emergency plan",
    "firefighter fatality",
]

DEFAULT_EXCLUDE_KEYWORDS = [
    "煤矿",
    "透水",
    "坍塌",
    "交通事故",
    "船舶碰撞",
    "地震",
    "洪水",
    "mining collapse",
    "traffic crash",
    "flood",
    "earthquake",
    "fall from height",
]

SUPPORTED_CHILD_EXTENSIONS = {
    "",
    ".htm",
    ".html",
    ".pdf",
    ".shtml",
}

SKIP_LINK_TEXTS = {
    "skip to content",
    "skip directly to search",
    "skip directly to site content",
    "here's how you know",
}


def resolve_project_path(settings, relative_path: str) -> Path:
    path = Path(relative_path)
    if path.is_absolute():
        return path

    repo_root = settings.get("REPO_ROOT") if settings else None
    if not repo_root:
        repo_root = Path.cwd()
    return Path(repo_root) / path


def safe_name(text: str) -> str:
    text = re.sub(r"[\\/:*?\"<>|]", "_", text)
    text = re.sub(r"\s+", "_", text).strip("_")
    return (text or "untitled")[:120]


def source_id_suffix(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()[:8].upper()


def response_metadata(response, *, sampled_at: str | None = None) -> dict:
    sampled_at = sampled_at or datetime.now().isoformat()
    content_type = response.headers.get(
        "Content-Type",
        b"",
    ).decode("utf-8", errors="ignore").lower()

    return {
        "http_status": response.status,
        "content_type": content_type,
        "etag": response.headers.get(
            "ETag",
            b"",
        ).decode("utf-8", errors="ignore") or None,
        "last_modified": response.headers.get(
            "Last-Modified",
            b"",
        ).decode("utf-8", errors="ignore") or None,
        "raw_body_sha256": hashlib.sha256(response.body).hexdigest(),
        "sampled_at": sampled_at,
    }


def keyword_hit(text: str, keywords: list[str]) -> bool:
    lowered = text.lower()
    return any(str(keyword).lower() in lowered for keyword in keywords)


def child_url_supported(url: str) -> bool:
    suffix = Path(urlparse(url).path).suffix.lower()
    return suffix in SUPPORTED_CHILD_EXTENSIONS


def canonical_url(url: str) -> str:
    parsed = urlparse(url)
    return parsed._replace(fragment="").geturl()


class CuratedFireDocsSpider(scrapy.Spider):
    name = "curated_fire_docs"

    custom_settings = {
        "ROBOTSTXT_OBEY": True,
        "DOWNLOAD_DELAY": 2,
        "CONCURRENT_REQUESTS_PER_DOMAIN": 1,
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._watchlist_payload: dict | None = None
        self._seen_urls: set[str] = set()

    def load_watchlist_payload(self) -> dict:
        if self._watchlist_payload is not None:
            return self._watchlist_payload

        repo_root = Path(self.settings.get("REPO_ROOT"))
        path = repo_root / "data" / "sources" / "static_watchlist.json"
        self._watchlist_payload = json.loads(path.read_text(encoding="utf-8"))
        return self._watchlist_payload

    def start_items(self) -> list[dict]:
        payload = self.load_watchlist_payload()
        return [
            dict(item)
            for item in payload.get("sources", [])
            if item.get("spider_name") == self.name
        ]

    def filters_for(self, item: dict) -> tuple[list[str], list[str]]:
        payload = self.load_watchlist_payload()
        filters = payload.get("filters", {}) if isinstance(payload, dict) else {}
        include = (
            item.get("include_keywords")
            or filters.get("include_keywords")
            or DEFAULT_INCLUDE_KEYWORDS
        )
        exclude = (
            item.get("exclude_keywords")
            or filters.get("exclude_keywords")
            or DEFAULT_EXCLUDE_KEYWORDS
        )
        return list(include), list(exclude)

    async def start(self):
        for item in self.start_items():
            yield scrapy.Request(
                item["source_url"],
                callback=self.parse_source,
                meta={"watch_item": item},
                dont_filter=True,
            )

    def parse_source(self, response):
        item = dict(response.meta["watch_item"])
        metadata = self.save_response(response, item)
        yield metadata

        if not item.get("follow_links", False):
            return

        if metadata.get("file_type") != "html":
            return

        for child in self.iter_child_requests(response, item):
            yield child

    def parse_child(self, response):
        item = dict(response.meta["watch_item"])
        yield self.save_response(response, item)

    def save_response(self, response, item: dict) -> dict:
        source_id = str(item["source_id"])
        title = str(item.get("title") or source_id)
        category = str(item.get("category") or "unknown")
        target_folder = resolve_project_path(
            self.settings,
            str(item["target_folder"]),
        )
        target_folder.mkdir(parents=True, exist_ok=True)

        access_date = datetime.now().isoformat()
        http_metadata = response_metadata(response, sampled_at=access_date)
        content_type = str(http_metadata["content_type"])
        is_pdf = (
            ".pdf" in urlparse(response.url).path.lower()
            or "application/pdf" in content_type
            or response.body.startswith(b"%PDF")
        )

        metadata = {
            "source_id": source_id,
            "parent_source_id": item.get("parent_source_id"),
            "source_group": item.get("source_group"),
            "title": title,
            "category": category,
            "source_url": response.url,
            "access_date": access_date,
            "spider_name": self.name,
            "status": "downloaded",
            **http_metadata,
        }

        filename_base = safe_name(f"{source_id}_{title}")
        if is_pdf:
            pdf_path = target_folder / f"{filename_base}.pdf"
            pdf_path.write_bytes(response.body)
            metadata["file_type"] = "pdf"
            metadata["raw_path"] = str(pdf_path)
            return metadata

        html_path = target_folder / f"{filename_base}.html"
        txt_path = target_folder / f"{filename_base}.txt"
        html_path.write_bytes(response.body)

        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "form", "aside"]):
            tag.decompose()
        text = soup.get_text("\n", strip=True)

        txt_header = (
            f"source_id: {source_id}\n"
            f"title: {title}\n"
            f"source_url: {response.url}\n"
            f"access_date: {access_date}\n"
            f"file_type: html\n\n"
        )
        txt_path.write_text(txt_header + text, encoding="utf-8")

        metadata["file_type"] = "html"
        metadata["raw_path"] = str(html_path)
        metadata["text_path"] = str(txt_path)
        return metadata

    def iter_child_requests(self, response, item: dict):
        include_keywords, exclude_keywords = self.filters_for(item)
        max_child_links = int(item.get("max_child_links", 5))
        source_domain = urlparse(response.url).netloc.lower()
        allowed_domains = {
            source_domain,
            *[
                str(domain).lower()
                for domain in item.get("allowed_child_domains", [])
            ],
        }
        same_domain_only = bool(item.get("same_domain_only", True))
        source_id = str(item["source_id"])
        source_title = str(item.get("title") or source_id)

        emitted = 0
        for anchor in response.css("a"):
            href = anchor.css("::attr(href)").get()
            if not href:
                continue

            full_url = canonical_url(urljoin(response.url, href))
            parsed = urlparse(full_url)
            if parsed.scheme not in {"http", "https"}:
                continue
            if full_url == canonical_url(response.url):
                continue
            if same_domain_only and parsed.netloc.lower() not in allowed_domains:
                continue
            if not child_url_supported(full_url):
                continue
            if full_url in self._seen_urls:
                continue

            anchor_text = " ".join(anchor.css("::text").getall()).strip()
            if anchor_text.strip().lower() in SKIP_LINK_TEXTS:
                continue
            match_text = f"{anchor_text} {full_url}"
            if exclude_keywords and keyword_hit(match_text, exclude_keywords):
                continue
            if include_keywords and not keyword_hit(match_text, include_keywords):
                continue

            emitted += 1
            if emitted > max_child_links:
                return

            self._seen_urls.add(full_url)
            child_title = anchor_text or Path(parsed.path).name or f"{source_title} child {emitted}"
            child_source_id = f"{source_id}_DOC_{source_id_suffix(full_url)}"
            child_item = {
                **item,
                "source_id": child_source_id,
                "title": child_title,
                "parent_source_id": source_id,
                "source_group": source_title,
                "source_url": full_url,
            }

            yield scrapy.Request(
                full_url,
                callback=self.parse_child,
                meta={"watch_item": child_item},
                dont_filter=True,
            )
