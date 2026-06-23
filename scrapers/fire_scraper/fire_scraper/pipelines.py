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
        raw_dir = spider.settings.get("RAW_DATA_DIR") or spider.settings.get("REPO_ROOT")
        if raw_dir:
            self.metadata_path = Path(raw_dir) / "mem_policy_metadata.jsonl"
        else:
            self.metadata_path = Path.cwd() / "mem_policy_metadata.jsonl"
        self.metadata_path.parent.mkdir(parents=True, exist_ok=True)
        # open file in append mode
        self._f = self.metadata_path.open("a", encoding="utf-8")

    def close_spider(self, spider):
        try:
            self._f.close()
        except Exception:
            pass

    def process_item(self, item, spider):
        try:
            line = json.dumps(dict(item), ensure_ascii=False)
            self._f.write(line + "\n")
            self._f.flush()
        except Exception:
            spider.logger.exception("Failed to write metadata line")
        return item
