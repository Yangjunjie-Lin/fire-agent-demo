import re
import hashlib
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse

import scrapy
from bs4 import BeautifulSoup
from pathlib import Path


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


class MemPolicySpider(scrapy.Spider):
    name = "mem_policy"

    custom_settings = {
        "ROBOTSTXT_OBEY": True,
        "DOWNLOAD_DELAY": 2,
    }

    start_items = [
        {
            "source_id": "SRC_REG_001",
            "title": "中华人民共和国消防法",
            "category": "regulation",
            "url": "https://www.119.gov.cn/gk/flfg/fl/2022/18485.shtml",
            "target_folder": "data/raw/regulations/cn_fire_law",
        },
        {
            "source_id": "SRC_REG_002",
            "title": "机关团体企业事业单位消防安全管理规定",
            "category": "regulation",
            "url": "https://www.mem.gov.cn/gk/zfxxgkpt/fdzdgknr/gz11/200111/P020211227542603500740.pdf",
            "target_folder": "data/raw/regulations/cn_unit_fire_management",
        },
        {
            "source_id": "SRC_REG_003",
            "title": "大型商业综合体消防安全管理规则",
            "category": "regulation",
            "url": "https://www.mem.gov.cn/gk/zfxxgkpt/fdzdgknr/202308/W020230822416173953848.pdf",
            "target_folder": "data/raw/regulations/cn_commercial_complex_rules",
        },
    ]

    async def start(self):
        for item in self.start_items:
            self.logger.info(
                f"Starting request for {item['source_id']} -> {item['url']}"
            )
            yield scrapy.Request(
                item["url"],
                callback=self.parse_source,
                meta=item,
                dont_filter=True,
            )

    def parse_source(self, response):
        self.logger.info(f"Received response {response.status} for {response.url}")
        source_id = response.meta["source_id"]
        title = response.meta["title"]
        category = response.meta["category"]
        target_folder = resolve_project_path(
            self.settings,
            response.meta["target_folder"]
        )
        self.logger.info(f"Resolved target folder: {target_folder}")
        target_folder.mkdir(parents=True, exist_ok=True)

        url_path = urlparse(response.url).path.lower()
        access_date = datetime.now().isoformat()
        http_metadata = response_metadata(response, sampled_at=access_date)
        content_type = str(http_metadata["content_type"])

        metadata = {
            "source_id": source_id,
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
            file_path = target_folder / f"{source_id}_{safe_name(title)}.pdf"
            try:
                file_path.write_bytes(response.body)
                self.logger.info(f"Wrote PDF to {file_path}")
            except Exception:
                self.logger.exception(f"Failed to write PDF to {file_path}")

            metadata["file_type"] = "pdf"
            metadata["raw_path"] = str(file_path)

            yield metadata

        else:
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
                f"access_date: {metadata['access_date']}\n"
                f"file_type: html\n\n"
            )

            txt_path.write_text(txt_header + text, encoding="utf-8")

            metadata["file_type"] = "html"
            metadata["raw_path"] = str(html_path)
            metadata["text_path"] = str(txt_path)

            yield metadata
