from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
import unittest


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


from fire_agent_demo.foundation.static_update import (  # noqa: E402
    build_current_source_samples,
    build_source_state,
    build_update_candidate,
    build_update_candidates,
    detect_source_changes,
    find_raw_file_from_watch_item,
    merge_update_candidates,
    run_static_update_sampling,
)


def make_watchlist(source_id: str = "SRC_TEST_001") -> list[dict[str, object]]:
    return [
        {
            "source_id": source_id,
            "title": "Test Source",
            "category": "regulation",
            "source_url": "https://example.com/test",
            "spider_name": "test_spider",
            "target_folder": "data/raw/test",
            "sample_frequency": "monthly",
            "priority": "high",
            "requires_human_review": True,
        }
    ]


def make_sample(
    *,
    source_id: str = "SRC_TEST_001",
    raw_hash: str = "raw-a",
    clean_text_hash: str = "clean-a",
) -> dict[str, object]:
    return {
        "source_id": source_id,
        "title": "Test Source",
        "category": "regulation",
        "source_url": "https://example.com/test",
        "spider_name": "test_spider",
        "target_folder": "data/raw/test",
        "sample_frequency": "monthly",
        "priority": "high",
        "requires_human_review": True,
        "sampled_at": "2026-06-30T00:00:00+00:00",
        "sample_status": "sampled",
        "raw_path": "data/raw/test/SRC_TEST_001.html",
        "file_type": "html",
        "raw_hash": raw_hash,
        "clean_text_hash": clean_text_hash,
        "clean_text_char_count": 100,
    }


def make_previous_state(
    *,
    source_id: str = "SRC_TEST_001",
    raw_hash: str = "raw-a",
    clean_text_hash: str = "clean-a",
) -> dict[str, object]:
    return {
        "stage": "static_source_state_v1",
        "sources": {
            source_id: {
                "source_id": source_id,
                "raw_hash": raw_hash,
                "clean_text_hash": clean_text_hash,
            }
        },
    }


class TestStaticUpdate(unittest.TestCase):
    def test_same_raw_hash_and_same_clean_text_hash_is_unchanged(self):
        watchlist = make_watchlist()
        samples = [make_sample()]
        previous_state = make_previous_state()

        changes = detect_source_changes(
            watchlist,
            samples,
            previous_state,
        )
        candidates = build_update_candidates(changes)

        self.assertEqual(changes[0]["change_status"], "unchanged")
        self.assertEqual(candidates, [])

    def test_new_source_generates_candidate(self):
        watchlist = make_watchlist()
        samples = [make_sample()]
        previous_state = {
            "stage": "static_source_state_v1",
            "sources": {},
        }

        changes = detect_source_changes(
            watchlist,
            samples,
            previous_state,
        )
        candidates = build_update_candidates(changes)

        self.assertEqual(changes[0]["change_status"], "new")
        self.assertEqual(len(candidates), 1)
        self.assertFalse(candidates[0]["approved_for_ingestion"])
        self.assertFalse(candidates[0]["auto_ingestion_allowed"])

    def test_changed_clean_text_hash_generates_candidate(self):
        watchlist = make_watchlist()
        samples = [
            make_sample(
                raw_hash="raw-a",
                clean_text_hash="clean-b",
            )
        ]
        previous_state = make_previous_state(
            raw_hash="raw-a",
            clean_text_hash="clean-a",
        )

        changes = detect_source_changes(
            watchlist,
            samples,
            previous_state,
        )
        candidates = build_update_candidates(changes)

        self.assertEqual(changes[0]["change_status"], "changed")
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0]["change_status"], "changed")
        self.assertFalse(candidates[0]["approved_for_ingestion"])

    def test_candidate_default_approved_for_ingestion_false(self):
        watchlist = make_watchlist()
        samples = [make_sample()]
        previous_state = {
            "stage": "static_source_state_v1",
            "sources": {},
        }

        changes = detect_source_changes(
            watchlist,
            samples,
            previous_state,
        )
        candidates = build_update_candidates(changes)

        candidate = candidates[0]

        self.assertEqual(candidate["review_status"], "pending")
        self.assertTrue(candidate["requires_human_review"])
        self.assertFalse(candidate["approved_for_ingestion"])
        self.assertFalse(candidate["auto_ingestion_allowed"])
        self.assertEqual(candidate["ingestion_target"], "manual_review_only")

    def test_candidate_id_is_stable_across_sample_times(self):
        change_a = {
            "source_id": "SRC_TEST_001",
            "change_status": "changed",
            "current_raw_hash": "raw-b",
            "current_clean_text_hash": "clean-b",
            "sampled_at": "2026-06-30T00:00:00+00:00",
        }
        change_b = {
            **change_a,
            "sampled_at": "2026-07-01T00:00:00+00:00",
        }

        candidate_a = build_update_candidate(change_a)
        candidate_b = build_update_candidate(change_b)

        self.assertEqual(
            candidate_a["candidate_id"],
            candidate_b["candidate_id"],
        )

    def test_mem_accident_listing_watch_source_can_match_listing_raw_file(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            target_folder = (
                root / "data" / "raw" / "cases" / "mem_accident_reports"
            )
            target_folder.mkdir(parents=True)

            raw_file = (
                target_folder
                / "MEM_ACCIDENT_REPORT_LISTING_应急管理部特别重大事故调查报告列表.html"
            )
            raw_file.write_text(
                "<html><body>事故调查报告列表</body></html>",
                encoding="utf-8",
            )

            watch_item = {
                "source_id": "MEM_ACCIDENT_REPORT_LISTING",
                "title": "应急管理部特别重大事故调查报告列表",
                "category": "case",
                "source_url": "https://www.mem.gov.cn/gk/sgcc/tbzdsgdcbg/",
                "spider_name": "mem_accident",
                "target_folder": str(target_folder),
                "sample_frequency": "monthly",
                "priority": "high",
                "requires_human_review": True,
            }

            path = find_raw_file_from_watch_item(watch_item)

            self.assertIsNotNone(path)
            self.assertEqual(path.name, raw_file.name)

    def test_merge_update_candidates_preserves_existing_pending_candidate(self):
        existing = [
            {
                "candidate_id": "UPD_001",
                "source_id": "SRC_TEST_001",
                "review_status": "pending",
                "approved_for_ingestion": False,
                "old_field": "keep",
            }
        ]
        new = [
            {
                "candidate_id": "UPD_001",
                "source_id": "SRC_TEST_001",
                "review_status": "pending",
                "approved_for_ingestion": False,
                "current_raw_hash": "new-hash",
            }
        ]

        merged = merge_update_candidates(
            existing,
            new,
            merged_at="2026-06-30T00:00:00+00:00",
        )

        self.assertEqual(len(merged), 1)
        self.assertEqual(merged[0]["candidate_id"], "UPD_001")
        self.assertEqual(merged[0]["review_status"], "pending")
        self.assertFalse(merged[0]["approved_for_ingestion"])
        self.assertEqual(merged[0]["current_raw_hash"], "new-hash")
        self.assertEqual(merged[0]["old_field"], "keep")

    def test_http_metadata_flows_to_state_and_candidate(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            raw_root = root / "data" / "raw"
            target_folder = raw_root / "test"
            target_folder.mkdir(parents=True)
            raw_file = target_folder / "SRC_TEST_001.html"
            raw_file.write_text(
                "<html><body>updated source</body></html>",
                encoding="utf-8",
            )

            watchlist = make_watchlist()
            watchlist[0]["target_folder"] = str(target_folder)

            metadata = {
                "source_id": "SRC_TEST_001",
                "raw_path": str(raw_file),
                "http_status": 200,
                "content_type": "text/html; charset=utf-8",
                "etag": '"etag-new"',
                "last_modified": "Wed, 01 Jul 2026 00:00:00 GMT",
                "raw_body_sha256": "crawler-body-sha",
            }

            samples = build_current_source_samples(
                watchlist,
                raw_root=raw_root,
                extracted_index={},
                metadata_records=[metadata],
                sampled_at="2026-07-01T00:00:00+00:00",
            )

            previous_state = {
                "stage": "static_source_state_v1",
                "sources": {
                    "SRC_TEST_001": {
                        "source_id": "SRC_TEST_001",
                        "raw_hash": "raw-previous",
                        "clean_text_hash": "clean-previous",
                        "etag": '"etag-old"',
                        "last_modified": "Tue, 30 Jun 2026 00:00:00 GMT",
                    }
                },
            }
            changes = detect_source_changes(
                watchlist,
                samples,
                previous_state,
            )
            candidates = build_update_candidates(changes)
            source_state = build_source_state(
                samples,
                previous_state=previous_state,
            )

            self.assertEqual(samples[0]["http_status"], 200)
            self.assertEqual(samples[0]["etag"], '"etag-new"')
            self.assertEqual(changes[0]["previous_etag"], '"etag-old"')
            self.assertEqual(changes[0]["current_etag"], '"etag-new"')

            candidate = candidates[0]
            self.assertEqual(candidate["http_status"], 200)
            self.assertEqual(candidate["content_type"], "text/html; charset=utf-8")
            self.assertEqual(candidate["raw_body_sha256"], "crawler-body-sha")
            self.assertEqual(candidate["previous_etag"], '"etag-old"')
            self.assertEqual(candidate["current_last_modified"], metadata["last_modified"])

            persisted = source_state["sources"]["SRC_TEST_001"]
            self.assertEqual(persisted["etag"], '"etag-new"')
            self.assertEqual(persisted["last_modified"], metadata["last_modified"])
            self.assertEqual(persisted["raw_body_sha256"], "crawler-body-sha")

    def test_sampling_does_not_modify_processed_assets(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            watchlist_path = root / "static_watchlist.json"
            state_path = root / "source_state.json"
            candidates_path = root / "update_candidates.jsonl"

            processed_4a = root / "data" / "processed" / "4A_cag_rules"
            processed_4b = root / "data" / "processed" / "4B_fire_kg_graphrag"
            processed_4c = root / "data" / "processed" / "4C_dynamic_tools"

            for path in [processed_4a, processed_4b, processed_4c]:
                path.mkdir(parents=True)
                (path / "sentinel.txt").write_text(
                    "unchanged",
                    encoding="utf-8",
                )

            watchlist_path.write_text(
                json.dumps(
                    {
                        "stage": "static_watchlist_v1",
                        "sources": make_watchlist(),
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            summary = run_static_update_sampling(
                watchlist_path=watchlist_path,
                state_path=state_path,
                candidates_path=candidates_path,
                previous_state={
                    "stage": "static_source_state_v1",
                    "sources": {},
                },
                current_samples=[make_sample()],
                persist=True,
            )

            self.assertEqual(summary["processed_asset_paths_touched"], [])
            self.assertFalse(summary["processed_asset_update_allowed"])

            for path in [processed_4a, processed_4b, processed_4c]:
                self.assertEqual(
                    (path / "sentinel.txt").read_text(encoding="utf-8"),
                    "unchanged",
                )

    def test_sampling_error_preserves_previous_source_state(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            watchlist_path = root / "static_watchlist.json"
            state_path = root / "source_state.json"
            candidates_path = root / "update_candidates.jsonl"

            watchlist_path.write_text(
                json.dumps(
                    {
                        "stage": "static_watchlist_v1",
                        "sources": make_watchlist(),
                    },
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )

            previous_state = make_previous_state(
                raw_hash="raw-previous",
                clean_text_hash="clean-previous",
            )
            error_sample = {
                "source_id": "SRC_TEST_001",
                "sample_status": "error",
                "error_type": "raw_file_not_found",
                "sampled_at": "2026-06-30T01:00:00+00:00",
            }

            summary = run_static_update_sampling(
                watchlist_path=watchlist_path,
                state_path=state_path,
                candidates_path=candidates_path,
                previous_state=previous_state,
                current_samples=[error_sample],
                persist=True,
            )

            persisted_state = json.loads(
                state_path.read_text(encoding="utf-8")
            )
            source_state = persisted_state["sources"]["SRC_TEST_001"]

            self.assertEqual(summary["error_source_count"], 1)
            self.assertEqual(source_state["raw_hash"], "raw-previous")
            self.assertEqual(
                source_state["clean_text_hash"],
                "clean-previous",
            )
            self.assertEqual(
                source_state["last_sample_error"]["error_type"],
                "raw_file_not_found",
            )
            self.assertEqual(
                source_state["last_sample_error"]["sample_status"],
                "error",
            )


if __name__ == "__main__":
    unittest.main()
