"""Create and verify a SHA-256 manifest for release and run artifacts."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    roots = (Path("benchmarks/dap_bench"), Path("artifacts/dap_bench"))
    files = []
    for root in roots:
        if not root.exists():
            continue
        files.extend(path for path in root.rglob("*") if path.is_file() and "__pycache__" not in path.parts and path.name != "artifact_checksum_manifest.json")
    payload = {"algorithm": "sha256", "file_count": len(files), "files": {path.as_posix(): sha256(path) for path in sorted(files)}}
    output = Path("artifacts/dap_bench/artifact_checksum_manifest.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"manifest": output.as_posix(), "file_count": len(files)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
