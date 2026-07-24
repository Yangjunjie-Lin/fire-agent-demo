"""Cross-platform byte policy for the frozen expert-validation package."""

from __future__ import annotations

import hashlib
from pathlib import Path


_TEXT_SUFFIXES = frozenset({".json", ".jsonl", ".md", ".mjs", ".py"})


def canonical_checksum_bytes(path: Path) -> bytes:
    """Return bytes in the package's platform-independent checksum form."""
    payload = path.read_bytes()
    if path.suffix.lower() in _TEXT_SUFFIXES:
        return payload.replace(b"\r\n", b"\n")
    return payload


def sha256_file(path: Path) -> str:
    return hashlib.sha256(canonical_checksum_bytes(path)).hexdigest()
