import re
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


class MemAccidentSpider(scrapy.Spider):
    name = "mem_accident"

    start_items = [
        {
            "url": "https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/",
            "category": "case",
            "target_folder": "data/raw/cases/mem_accident_reports",
        }
    ]

    keywords = ["火灾", "爆炸", "燃气", "商贸", "医院"]

    max_reports = 10
    count = 0

    custom_settings = {
        "ROBOTSTXT_OBEY": True,
        "DOWNLOAD_DELAY": 2,
    }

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

        for a in response.css("a"):
            title = "".join(a.css("::text").getall()).strip()
            href = a.css("::attr(href)").get()

            if not title or not href:
                continue

            if not any(k in title for k in self.keywords):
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
        content_type = response.headers.get(
            "Content-Type",
            b"",
        ).decode("utf-8", errors="ignore").lower()
        access_date = datetime.now().isoformat()

        metadata = {
            "source_id": source_id,
            "title": title,
            "category": category,
            "source_url": response.url,
            "access_date": access_date,
            "status": "downloaded",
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
