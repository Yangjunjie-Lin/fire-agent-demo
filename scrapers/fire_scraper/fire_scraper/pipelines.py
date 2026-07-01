# Define your item pipelines here
#
# Don't forget to add your pipeline to the ITEM_PIPELINES setting
# See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html


# useful for handling different item types with a single interface
from itemadapter import ItemAdapter
import json
from pathlib import Path




class FireScraperPipeline:
    def open_spider(self, spider):
        self._f = None
        if spider.settings.getbool("DISABLE_METADATA_PIPELINE", False):
            spider.logger.info("Metadata pipeline disabled for this crawl")
            return

        raw_dir = spider.settings.get("RAW_DATA_DIR") or spider.settings.get("REPO_ROOT")
        metadata_name = f"{spider.name}_metadata.jsonl"
        if raw_dir:
            self.metadata_path = Path(raw_dir) / metadata_name
        else:
            self.metadata_path = Path.cwd() / metadata_name
        self.metadata_path.parent.mkdir(parents=True, exist_ok=True)
        # open file in append mode
        self._f = self.metadata_path.open("a", encoding="utf-8")

    def close_spider(self, spider):
        if self._f is None:
            return

        try:
            self._f.close()
        except Exception:
            pass

    def process_item(self, item, spider):
        if self._f is None:
            return item

        try:
            line = json.dumps(dict(item), ensure_ascii=False)
            self._f.write(line + "\n")
            self._f.flush()
        except Exception:
            spider.logger.exception("Failed to write metadata line")
        return item
