from __future__ import annotations

import json

from scripts.evaluation.quarantine_judge_protocol_drift import quarantine_protocol_drift


def _write_jsonl(path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "".join(json.dumps(row) + "\n" for row in rows),
        encoding="utf-8",
    )


def test_quarantine_removes_only_drifted_metric_units_and_preserves_history(tmp_path) -> None:
    root = tmp_path / "deepeval"
    expected = {
        "system_id": "system-a",
        "case_id": "case-1",
        "metric_id": "answer_relevancy",
        "provider_id": "provider-a",
        "actual_response_model": "model-a",
        "protocol": "openai_chat_completions",
        "request_id": "request-a",
    }
    drift = {
        "system_id": "system-a",
        "case_id": "case-2",
        "metric_id": "answer_relevancy",
        "provider_id": "provider-b",
        "actual_response_model": "model-b",
        "protocol": "openai_chat_completions",
        "request_id": "request-b",
    }
    _write_jsonl(root / "judge_call_receipts.jsonl", [expected, drift])
    _write_jsonl(
        root / "redacted_judge_responses.jsonl",
        [{"request_id": "request-a"}, {"request_id": "request-b"}],
    )
    _write_jsonl(
        root / "per_case_scores.jsonl",
        [
            {**expected, "status": "completed"},
            {**drift, "status": "completed"},
        ],
    )
    _write_jsonl(root / "judge_failures.jsonl", [])
    (root / "completed_cache.json").write_text('{"opaque": {}}\n', encoding="utf-8")

    report = quarantine_protocol_drift(
        root,
        expected_provider="provider-a",
        expected_model="model-a",
        expected_protocol="openai_chat_completions",
        quarantine_id="attempt-1",
    )

    assert report["quarantined_drift_receipts"] == 1
    assert report["removed_final_metric_rows"] == 1
    receipts = [json.loads(line) for line in (root / "judge_call_receipts.jsonl").read_text().splitlines()]
    assert [row["request_id"] for row in receipts] == ["request-a"]
    rows = [json.loads(line) for line in (root / "per_case_scores.jsonl").read_text().splitlines()]
    assert [row["case_id"] for row in rows] == ["case-1"]
    assert (root / "quarantine/attempt-1/judge_call_receipts.jsonl").is_file()
    assert json.loads((root / "completed_cache.json").read_text()) == {}
