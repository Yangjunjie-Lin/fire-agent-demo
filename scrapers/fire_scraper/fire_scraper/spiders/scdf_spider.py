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


class ScdfSpider(scrapy.Spider):
    name = "scdf_docs"

    custom_settings = {
        "ROBOTSTXT_OBEY": True,
        "DOWNLOAD_DELAY": 2,
    }

    start_items = [
        {
            "source_group": "SCDF Fire Code 2023",
            "category": "regulation",
            "url": "https://www.scdf.gov.sg/fire-safety-services-listing/fire-code-2023",
            "target_folder": "data/raw/regulations/scdf_fire_code",
        },
        {
            "source_group": "SCDF Emergency Response Plan",
            "category": "sop",
            "url": "https://www.scdf.gov.sg/fire-safety-services-listing/emergency-response-plan",
            "target_folder": "data/raw/sop/scdf_erp",
        },
        {
            "source_group": "SCDF CERT",
            "category": "sop",
            "url": "https://www.scdf.gov.sg/fire-safety-services-listing/company-emergency-response-cert",
            "target_folder": "data/raw/sop/scdf_cert",
        },
    ]

    async def start(self):
        for item in self.start_items:
            self.logger.info(
                f"Starting request for {item['source_group']} -> {item['url']}"
            )
            yield scrapy.Request(
                item["url"],
                callback=self.parse_listing,
                meta=item,
                dont_filter=True,
            )

    def parse_listing(self, response):
        self.logger.info(f"Received listing response {response.status} for {response.url}")

        source_group = response.meta["source_group"]
        category = response.meta["category"]
        target_folder = resolve_project_path(
            self.settings,
            response.meta["target_folder"],
        )
        self.logger.info(f"Resolved target folder: {target_folder}")
        target_folder.mkdir(parents=True, exist_ok=True)

        access_date = datetime.now().isoformat()
        http_metadata = response_metadata(response, sampled_at=access_date)

        # 保存页面本身
        page_id = safe_name(source_group)
        html_path = target_folder / f"{page_id}.html"
        txt_path = target_folder / f"{page_id}.txt"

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
            f"source_group: {source_group}\n"
            f"source_url: {response.url}\n"
            f"access_date: {access_date}\n"
            f"file_type: html\n\n"
        )

        try:
            txt_path.write_text(txt_header + text, encoding="utf-8")
            self.logger.info(f"Wrote text to {txt_path}")
        except Exception:
            self.logger.exception(f"Failed to write text to {txt_path}")

        yield {
            "source_id": page_id,
            "title": source_group,
            "category": category,
            "source_url": response.url,
            "access_date": access_date,
            "file_type": "html",
            "raw_path": str(html_path),
            "text_path": str(txt_path),
            "status": "downloaded",
            **http_metadata,
        }

        # 抓 PDF 链接
        for a in response.css("a"):
            href = a.css("::attr(href)").get()
            title = " ".join(a.css("::text").getall()).strip()

            if not href:
                continue

            full_url = urljoin(response.url, href)

            if ".pdf" not in full_url.lower():
                continue

            yield scrapy.Request(
                full_url,
                callback=self.parse_pdf,
                meta={
                    "source_group": source_group,
                    "category": category,
                    "title": title or Path(urlparse(full_url).path).name,
                    "target_folder": response.meta["target_folder"],
                },
            )

    def parse_pdf(self, response):
        self.logger.info(f"Received PDF response {response.status} for {response.url}")

        source_group = response.meta["source_group"]
        category = response.meta["category"]
        title = response.meta["title"]
        target_folder = resolve_project_path(
            self.settings,
            response.meta["target_folder"],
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

        source_id = safe_name(f"{source_group}_{title}")

        if not is_pdf:
            self.logger.warning(
                f"Expected PDF but got Content-Type={content_type!r} for {response.url}"
            )

        pdf_path = target_folder / f"{source_id}.pdf"

        try:
            pdf_path.write_bytes(response.body)
            self.logger.info(f"Wrote PDF to {pdf_path}")
        except Exception:
            self.logger.exception(f"Failed to write PDF to {pdf_path}")

        yield {
            "source_id": source_id,
            "title": title,
            "category": category,
            "source_group": source_group,
            "source_url": response.url,
            "access_date": access_date,
            "file_type": "pdf",
            "raw_path": str(pdf_path),
            "status": "downloaded",
            **http_metadata,
        }
