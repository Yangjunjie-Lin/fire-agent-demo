from __future__ import annotations

from expert_validation.v1.checksum_policy import canonical_checksum_bytes


def test_text_checksum_bytes_normalize_windows_line_endings(tmp_path) -> None:
    path = tmp_path / "protocol.md"
    path.write_bytes(b"one\r\ntwo\r\n")
    assert canonical_checksum_bytes(path) == b"one\ntwo\n"


def test_binary_checksum_bytes_are_not_normalized(tmp_path) -> None:
    path = tmp_path / "packet.xlsx"
    payload = b"PK\x03\x04\r\n"
    path.write_bytes(payload)
    assert canonical_checksum_bytes(path) == payload
