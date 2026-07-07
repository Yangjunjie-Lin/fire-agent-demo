import re
import hashlib
from pathlib import Path
from datetime import datetime
from urllib.parse import urljoin, urlparse

import scrapy
from bs4 import BeautifulSoup


def resolve_project_path(settings, relative_path: str) -> Path:
    path = Path(relative_path)

    if path.is_absolute():
        return path

    repo_root = settings.get("REPO_ROOT") if settings else None
    if not repo_root:
        # fallback to current working directory if REPO_ROOT not available
        repo_root = Path.cwd()
    return Path(repo_root) / path


def safe_name(text: str) -> str:
    text = re.sub(r"[\\/:*?\"<>|]", "_", text)
    text = re.sub(r"\s+", "_", text)
    return text[:120]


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


class MemAccidentSpider(scrapy.Spider):
    name = "mem_accident"

    start_items = [
        {
            "url": "https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/",
            "category": "case",
            "target_folder": "data/raw/cases/mem_accident_reports",
        }
    ]

    include_keywords = [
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
    ]
    exclude_keywords = [
        "煤矿",
        "透水",
        "坍塌",
        "交通事故",
        "船舶碰撞",
        "地震",
        "洪水",
    ]

    max_reports = 10
    count = 0

    custom_settings = {
        "ROBOTSTXT_OBEY": True,
        "DOWNLOAD_DELAY": 2,
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._attachment_hashes_by_parent: dict[str, set[str]] = {}

    async def start(self):
        for item in self.start_items:
            self.logger.info(f"Starting request for accident listing -> {item['url']}")
            yield scrapy.Request(
                item["url"],
                callback=self.parse_listing,
                meta=item,
                dont_filter=True,
            )

    def parse_listing(self, response):
        self.logger.info(f"Received listing response {response.status} for {response.url}")

        source_id = "MEM_ACCIDENT_REPORT_LISTING"
        title = "应急管理部特别重大事故调查报告列表"
        listing_title = title
        category = response.meta["category"]
        target_folder = resolve_project_path(
            self.settings,
            response.meta["target_folder"],
        )
        target_folder.mkdir(parents=True, exist_ok=True)

        access_date = datetime.now().isoformat()
        http_metadata = response_metadata(response, sampled_at=access_date)
        html_path = target_folder / f"{source_id}_{safe_name(title)}.html"
        txt_path = target_folder / f"{source_id}_{safe_name(title)}.txt"

        try:
            html_path.write_bytes(response.body)
            self.logger.info(f"Wrote listing HTML to {html_path}")
        except Exception:
            self.logger.exception(f"Failed to write listing HTML to {html_path}")

        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()

        text = soup.get_text("\n", strip=True)

        txt_header = (
            f"source_id: {source_id}\n"
            f"title: {title}\n"
            f"source_url: {response.url}\n"
            f"access_date: {access_date}\n"
            f"file_type: html\n\n"
        )

        try:
            txt_path.write_text(txt_header + text, encoding="utf-8")
            self.logger.info(f"Wrote listing text to {txt_path}")
        except Exception:
            self.logger.exception(f"Failed to write listing text to {txt_path}")

        yield {
            "source_id": source_id,
            "title": title,
            "category": category,
            "source_url": response.url,
            "access_date": access_date,
            "file_type": "html",
            "raw_path": str(html_path),
            "text_path": str(txt_path),
            "status": "downloaded",
            **http_metadata,
        }

        for a in response.css("a"):
            title = "".join(a.css("::text").getall()).strip()
            href = a.css("::attr(href)").get()

            if not title or not href:
                continue

            if not any(k in title for k in self.include_keywords):
                continue

            if any(k in title for k in self.exclude_keywords):
                continue

            if self.count >= self.max_reports:
                return

            full_url = urljoin(response.url, href)
            self.count += 1

            yield scrapy.Request(
                full_url,
                callback=self.parse_report,
                meta={
                    "source_id": f"SRC_CASE_{self.count:03d}",
                    "parent_source_id": source_id,
                    "source_group": listing_title,
                    "title": title,
                    "category": response.meta["category"],
                    "target_folder": response.meta["target_folder"],
                },
            )

    def parse_report(self, response):
        self.logger.info(f"Received report response {response.status} for {response.url}")

        source_id = response.meta["source_id"]
        title = response.meta["title"]
        category = response.meta["category"]
        target_folder = resolve_project_path(
            self.settings,
            response.meta["target_folder"],
        )
        self.logger.info(f"Resolved target folder: {target_folder}")
        target_folder.mkdir(parents=True, exist_ok=True)

        url_path = urlparse(response.url).path.lower()
        access_date = datetime.now().isoformat()
        http_metadata = response_metadata(response, sampled_at=access_date)
        content_type = str(http_metadata["content_type"])

        metadata = {
            "source_id": source_id,
            "parent_source_id": response.meta.get("parent_source_id"),
            "source_group": response.meta.get("source_group"),
            "title": title,
            "category": category,
            "source_url": response.url,
            "access_date": access_date,
            "status": "downloaded",
            **http_metadata,
        }

        is_pdf = (
            ".pdf" in url_path
            or "application/pdf" in content_type
            or response.body.startswith(b"%PDF")
        )

        if is_pdf:
            pdf_path = target_folder / f"{source_id}_{safe_name(title)}.pdf"

            try:
                pdf_path.write_bytes(response.body)
                self.logger.info(f"Wrote PDF to {pdf_path}")
            except Exception:
                self.logger.exception(f"Failed to write PDF to {pdf_path}")

            metadata["file_type"] = "pdf"
            metadata["raw_path"] = str(pdf_path)
            yield metadata
            return

        html_path = target_folder / f"{source_id}_{safe_name(title)}.html"
        txt_path = target_folder / f"{source_id}_{safe_name(title)}.txt"

        try:
            html_path.write_bytes(response.body)
            self.logger.info(f"Wrote HTML to {html_path}")
        except Exception:
            self.logger.exception(f"Failed to write HTML to {html_path}")

        soup = BeautifulSoup(response.text, "html.parser")
        for tag in soup(["script", "style", "nav", "footer"]):
            tag.decompose()

        text = soup.get_text("\n", strip=True)

        txt_header = (
            f"source_id: {source_id}\n"
            f"title: {title}\n"
            f"source_url: {response.url}\n"
            f"access_date: {access_date}\n"
            f"file_type: html\n\n"
        )

        try:
            txt_path.write_text(txt_header + text, encoding="utf-8")
            self.logger.info(f"Wrote text to {txt_path}")
        except Exception:
            self.logger.exception(f"Failed to write text to {txt_path}")

        metadata["file_type"] = "html"
        metadata["raw_path"] = str(html_path)
        metadata["text_path"] = str(txt_path)

        yield metadata

        all_pdf_links = []
        download_pdf_links = []
        for anchor in response.css("a"):
            href = anchor.css("::attr(href)").get()
            if not href:
                continue
            full_url = urljoin(response.url, href)
            if ".pdf" not in urlparse(full_url).path.lower():
                continue
            if full_url not in all_pdf_links:
                all_pdf_links.append(full_url)
            anchor_text = "".join(anchor.css("::text").getall())
            if "下载" in anchor_text and full_url not in download_pdf_links:
                download_pdf_links.append(full_url)

        # MEM pages often expose the same attachment twice: a relative title link
        # and a canonical "下载" link. Prefer the canonical links to avoid duplicates.
        pdf_links = download_pdf_links or all_pdf_links

        for attachment_number, pdf_url in enumerate(pdf_links, start=1):
            yield scrapy.Request(
                pdf_url,
                callback=self.parse_attachment,
                meta={
                    "source_id": f"{source_id}_PDF_{attachment_number:02d}",
                    "parent_source_id": source_id,
                    "title": title,
                    "category": category,
                    "target_folder": response.meta["target_folder"],
                    "source_page_url": response.url,
                },
            )

    def parse_attachment(self, response):
        source_id = response.meta["source_id"]
        title = response.meta["title"]
        parent_source_id = response.meta["parent_source_id"]
        target_folder = resolve_project_path(self.settings, response.meta["target_folder"])
        target_folder.mkdir(parents=True, exist_ok=True)
        pdf_path = target_folder / f"{source_id}_{safe_name(title)}.pdf"

        access_date = datetime.now().isoformat()
        http_metadata = response_metadata(response, sampled_at=access_date)
        content_type = str(http_metadata["content_type"])
        if "application/pdf" not in content_type and not response.body.startswith(b"%PDF"):
            self.logger.warning("Attachment is not a PDF: %s", response.url)
            return

        content_hash = str(http_metadata["raw_body_sha256"])
        seen_hashes = self._attachment_hashes_by_parent.setdefault(parent_source_id, set())
        if content_hash in seen_hashes:
            self.logger.info(
                "Skipped duplicate attachment for %s: %s",
                parent_source_id,
                response.url,
            )
            return
        seen_hashes.add(content_hash)

        pdf_path.write_bytes(response.body)
        yield {
            "source_id": source_id,
            "parent_source_id": parent_source_id,
            "title": title,
            "category": response.meta["category"],
            "source_url": response.url,
            "source_page_url": response.meta["source_page_url"],
            "access_date": access_date,
            "file_type": "pdf",
            "raw_path": str(pdf_path),
            "status": "downloaded",
            **http_metadata,
        }
