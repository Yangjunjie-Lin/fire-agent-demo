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
    build_update_candidates,
    detect_source_changes,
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
